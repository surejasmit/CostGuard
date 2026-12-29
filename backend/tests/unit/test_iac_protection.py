import json
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from unittest.mock import MagicMock

import pytest

from app.models.attribution import AttributionMethod, OwnerType
from app.models.finding import Finding, FindingStatus, RiskLevel
from app.models.remediation_policy import PolicyMode, RemediationPolicy
from app.policy.engine import DecisionOutcome, PolicyEngine
from app.remediators.actions import DeleteVolumeRemediator
from app.remediators.base import GuardrailViolationError
from app.scanners.base import ScanContext
from app.services.cloudtrail_attribution import CloudTrailAttributionLookup
from app.services.iac_detection import (
    detect_iac_from_cloudtrail_user_agent,
    detect_iac_from_tags,
    resolve_finding_iac,
)
from app.services.pricing import PricingService


def test_detect_iac_from_tags_variants() -> None:
    tf = detect_iac_from_tags({"ManagedBy": "terraform", "Environment": "prod"})
    assert tf is not None
    assert tf["managed"] is True
    assert tf["provider"] == "terraform"
    assert tf["source"] == "tag"

    tofu = detect_iac_from_tags({"managed_by": "OpenTofu"})
    assert tofu is not None and tofu["provider"] == "terraform"

    tf_ns = detect_iac_from_tags({"terraform:workspace": "payments-prod"})
    assert tf_ns is not None and tf_ns["provider"] == "terraform"

    cfn = detect_iac_from_tags({"aws:cloudformation:stack-name": "CostGuard-Onboarding"})
    assert cfn is not None
    assert cfn["provider"] == "cloudformation"
    assert cfn["stack_name"] == "CostGuard-Onboarding"

    assert detect_iac_from_tags({"Owner": "alice", "Environment": "dev"}) is None
    assert detect_iac_from_tags({}) is None


def test_cloudtrail_lookup_identifies_untagged_terraform_and_creator() -> None:
    now = datetime(2026, 12, 29, 12, 0, tzinfo=UTC)
    ct_event_payload = {
        "userIdentity": {"type": "IAMUser", "userName": "dev-user-07"},
        "userAgent": "APN/1.0 HashiCorp/1.0 Terraform/1.9.5 (+https://www.terraform.io)",
    }
    mock_ct = MagicMock()
    mock_ct.lookup_events.return_value = {
        "Events": [
            {
                "EventId": "evt-tf-123",
                "EventName": "RunInstances",
                "EventTime": now - timedelta(days=5),
                "CloudTrailEvent": json.dumps(ct_event_payload),
            }
        ]
    }
    mock_ctx = MagicMock(spec=ScanContext)
    mock_ctx.client.return_value = mock_ct

    owner, owner_type, method, _, evidence = CloudTrailAttributionLookup(
        min_interval_seconds=0.0
    ).lookup_creation_owner(
        mock_ctx,
        resource_id="i-0abc1234567890def",
        resource_arn="arn:aws:ec2:us-east-1:123456789012:instance/i-0abc1234567890def",
        resource_type="ec2_instance",
        region="us-east-1",
        created_at=now - timedelta(days=5),
        now=now,
    )

    assert owner == "dev-user-07"
    assert owner_type == OwnerType.IAM_USER
    assert method == AttributionMethod.CLOUDTRAIL
    assert evidence["iac"]["managed"] is True
    assert evidence["iac"]["provider"] == "terraform"
    assert evidence["iac"]["source"] == "cloudtrail_user_agent"
    assert evidence["iac"]["owner"] == "dev-user-07"

    assert detect_iac_from_cloudtrail_user_agent("console.ec2.amazonaws.com") is None


def test_policy_engine_blocks_auto_remediation_on_iac_findings() -> None:
    engine = PolicyEngine()
    now = datetime.now(UTC)
    policy = RemediationPolicy(
        org_id=uuid.uuid4(),
        action_type="stop_instance",
        mode=PolicyMode.AUTO,
        grace_period_days=0,
        min_consecutive_scans=1,
        allow_medium_high_auto=True,
        max_actions_per_run=10,
        max_savings_per_run_usd=Decimal("500.00"),
        excluded_tags={"costguard:ignore": "true"},
        excluded_resource_ids=[],
    )

    tagged_tf = Finding(
        id=uuid.uuid4(),
        org_id=policy.org_id,
        aws_account_id=uuid.uuid4(),
        resource_id="i-tf-tagged",
        region="us-east-1",
        resource_type="ec2_instance",
        reason="Idle EC2",
        evidence={},
        tags={"ManagedBy": "terraform"},
        estimated_monthly_savings_usd=Decimal("30.00"),
        risk_level=RiskLevel.LOW,
        recommended_action="stop_instance",
        status=FindingStatus.OPEN,
        consecutive_scans=3,
        first_seen_at=now - timedelta(days=10),
        last_seen_at=now,
    )
    untagged_ct_tf = Finding(
        id=uuid.uuid4(),
        org_id=policy.org_id,
        aws_account_id=uuid.uuid4(),
        resource_id="i-tf-untagged",
        region="us-east-1",
        resource_type="ec2_instance",
        reason="Idle EC2",
        evidence={
            "iac": {
                "managed": True,
                "provider": "terraform",
                "source": "cloudtrail_user_agent",
                "owner": "dev-user-07",
            }
        },
        tags={},
        estimated_monthly_savings_usd=Decimal("30.00"),
        risk_level=RiskLevel.LOW,
        recommended_action="stop_instance",
        status=FindingStatus.OPEN,
        consecutive_scans=3,
        first_seen_at=now - timedelta(days=10),
        last_seen_at=now,
    )
    manual_waste = Finding(
        id=uuid.uuid4(),
        org_id=policy.org_id,
        aws_account_id=uuid.uuid4(),
        resource_id="i-manual-01",
        region="us-east-1",
        resource_type="ec2_instance",
        reason="Idle EC2",
        evidence={},
        tags={},
        estimated_monthly_savings_usd=Decimal("30.00"),
        risk_level=RiskLevel.LOW,
        recommended_action="stop_instance",
        status=FindingStatus.OPEN,
        consecutive_scans=3,
        first_seen_at=now - timedelta(days=10),
        last_seen_at=now,
    )

    d1 = engine.evaluate_finding(tagged_tf, policy, now=now)
    d2 = engine.evaluate_finding(untagged_ct_tf, policy, now=now)
    d3 = engine.evaluate_finding(manual_waste, policy, now=now)

    assert d1.outcome == DecisionOutcome.NOTIFY
    assert d1.guardrails.get("iac_managed") is True
    assert d2.outcome == DecisionOutcome.NOTIFY
    assert d2.guardrails.get("iac_managed") is True
    assert "dev-user-07" in d2.reason
    assert d3.outcome == DecisionOutcome.AUTO_REMEDIATE
    assert resolve_finding_iac(untagged_ct_tf.tags, untagged_ct_tf.evidence)["provider"] == "terraform"


def test_remediator_live_guard_blocks_terraform_tagged_resource() -> None:
    rem = DeleteVolumeRemediator()
    with pytest.raises(GuardrailViolationError, match="Terraform"):
        rem.assert_not_ignored({"ManagedBy": "terraform"})
    # Unused PricingService import sanity
    assert PricingService is not None
