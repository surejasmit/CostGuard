import json
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import boto3
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.attribution import AttributionConfidence, AttributionMethod, OwnerType
from app.models.aws_account import AWSAccount
from app.models.finding import Finding
from app.models.notification_channel import NotificationChannel, NotificationChannelType
from app.services.attribution import CostAttributionService
from app.services.aws_sts import AwsStsService
from app.services.cloudtrail_attribution import CloudTrailAttributionLookup
from app.services.cost_explorer import CostExplorerReconciliationService
from app.services.kms import KmsEncryptionService
from app.services.notifications import NotificationService
from app.services.pricing import PricingService
from app.services.remediation_runner import RemediationRunnerService


def test_phase_d_4_user_e2e_reconciliation_digest_and_owner_policy(
    client: TestClient,
    db_session: Session,
    aws_mocks: dict[str, object],
) -> None:
    # 1. Register org & connect sandbox account (with both Scan + Remediation roles)
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "phased@costguard.io",
            "password": "StrongPassword123!",
            "full_name": "Phase D Owner",
            "organization_name": "Phase D Org",
        },
    )
    from app.models.organization import PlanTier
    from app.services.entitlements import require_test_org_plan

    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    org_id = uuid.UUID(client.get("/api/v1/auth/me", headers=headers).json()["org_id"])
    require_test_org_plan(db_session, org_id, PlanTier.TEAM)
    db_session.commit()
    init = client.post(
        "/api/v1/accounts/onboarding",
        headers=headers,
        json={"name": "4-User Phase D Sandbox", "enable_remediation": True},
    ).json()
    acct_id = init["account_id"]
    trust = json.dumps(
        {
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Effect": "Allow",
                    "Principal": {"AWS": "arn:aws:iam::123456789012:root"},
                    "Action": "sts:AssumeRole",
                    "Condition": {"StringEquals": {"sts:ExternalId": init["external_id"]}},
                }
            ],
        }
    )
    scan_role = aws_mocks["iam"].create_role(
        RoleName=f"CGScanD-{acct_id[:8]}", AssumeRolePolicyDocument=trust
    )
    rem_role = aws_mocks["iam"].create_role(
        RoleName=f"CGRemD-{acct_id[:8]}", AssumeRolePolicyDocument=trust
    )
    conn = client.post(
        f"/api/v1/accounts/{acct_id}/connect",
        headers=headers,
        json={
            "role_arn": scan_role["Role"]["Arn"],
            "remediation_role_arn": rem_role["Role"]["Arn"],
        },
    )
    assert conn.status_code == 200

    # 2. Provision wasteful resources across 4 IAM users (tagged + untagged CloudTrail)
    ec2 = boto3.client("ec2", region_name="us-east-1")
    alice_vol = ec2.create_volume(
        AvailabilityZone="us-east-1a",
        Size=25,
        VolumeType="gp3",
        TagSpecifications=[
            {
                "ResourceType": "volume",
                "Tags": [
                    {"Key": "Owner", "Value": "cg-attr-alice"},
                    {"Key": "environment", "Value": "dev"},
                ],
            }
        ],
    )["VolumeId"]
    bob_vol = ec2.create_volume(AvailabilityZone="us-east-1a", Size=50, VolumeType="gp3")[
        "VolumeId"
    ]
    carol_eip = ec2.allocate_address(Domain="vpc")["AllocationId"]
    dave_vol = ec2.create_volume(
        AvailabilityZone="us-east-1a",
        Size=10,
        VolumeType="gp3",
        TagSpecifications=[
            {"ResourceType": "volume", "Tags": [{"Key": "CreatedBy", "Value": "cg-attr-dave"}]}
        ],
    )["VolumeId"]

    # Seed Scan findings across two timestamps + backdate first_seen_at so grace period passes
    for _ in range(2):
        scan_resp = client.post(
            "/api/v1/scans",
            headers=headers,
            json={"aws_account_id": acct_id, "regions": ["us-east-1"]},
        )
        assert scan_resp.status_code == 201

    old_seen = datetime.now(UTC) - timedelta(days=10)
    for f in db_session.query(Finding).filter_by(aws_account_id=uuid.UUID(acct_id)).all():
        f.first_seen_at = old_seen
    db_session.commit()

    # Enable Cost Explorer reconciliation flag
    upd_settings = client.put(
        f"/api/v1/accounts/{acct_id}/attribution/settings",
        headers=headers,
        json={
            "tag_keys": ["Owner", "CreatedBy", "Team", "aws:createdBy"],
            "cloudtrail_enabled": True,
            "athena_enabled": False,
            "cost_explorer_enabled": True,
            "retention_days": 90,
        },
    )
    assert upd_settings.status_code == 200

    # Mock CloudTrail + Cost Explorer reconciliation
    class _SimCloudTrail(CloudTrailAttributionLookup):
        def lookup_creation_owner(self, ctx, *, resource_id, **kwargs):
            if resource_id == bob_vol:
                return (
                    "cg-attr-bob",
                    OwnerType.IAM_USER,
                    AttributionMethod.CLOUDTRAIL,
                    AttributionConfidence.MEDIUM,
                    {
                        "source": "cloudtrail",
                        "event_name": "CreateVolume",
                        "raw_identity": "cg-attr-bob",
                    },
                )
            if resource_id == carol_eip:
                return (
                    "cg-attr-carol",
                    OwnerType.IAM_USER,
                    AttributionMethod.CLOUDTRAIL,
                    AttributionConfidence.MEDIUM,
                    {
                        "source": "cloudtrail",
                        "event_name": "AllocateAddress",
                        "raw_identity": "cg-attr-carol",
                    },
                )
            return super().lookup_creation_owner(ctx, resource_id=resource_id, **kwargs)

    class _SimCostExplorer(CostExplorerReconciliationService):
        def fetch_monthly_billed_by_owner(self, ctx, *, tag_keys, mappings=None, as_of_date=None):
            # Alice=$2.00 est ($1.90 billed), Bob=$4.00 est ($4.10 billed), Carol=$3.65, Dave=$0.80
            return (
                {
                    "cg-attr-alice": Decimal("1.90"),
                    "cg-attr-bob": Decimal("4.10"),
                    "cg-attr-carol": Decimal("3.65"),
                    "cg-attr-dave": Decimal("0.85"),
                },
                {"status": "reconciled", "tag_key": "Owner"},
            )

    kms = KmsEncryptionService(kms_client=aws_mocks["kms"], key_id="alias/costguard-data-key")
    attr_svc = CostAttributionService(
        kms=kms,
        sts=AwsStsService(sts_client=aws_mocks["sts"]),
        pricing=PricingService(enable_remote_api=False),
        cloudtrail_lookup=_SimCloudTrail(min_interval_seconds=0.0),
        cost_explorer=_SimCostExplorer(),
    )
    from app.api.deps import get_attribution_service, get_owner_digest_service
    from app.main import app

    slack_payloads: list[dict] = []

    class _Resp:
        def raise_for_status(self):
            return None

    def _fake_post(url, **kwargs):
        slack_payloads.append({"url": url, "json": kwargs["json"]})
        return _Resp()

    notif_svc = NotificationService(kms=kms, http_post=_fake_post)
    ch = NotificationChannel(
        id=uuid.uuid4(),
        org_id=uuid.UUID(reg.json()["user"]["org_id"])
        if "user" in reg.json()
        else db_session.query(AWSAccount).filter_by(id=uuid.UUID(acct_id)).one().org_id,
        name="FinOps Slack",
        channel_type=NotificationChannelType.SLACK,
        target_encrypted="tmp",
        target_preview="https://hooks.slack.com/***",
        enabled=True,
    )
    ch.target_encrypted = notif_svc.encrypt_target(
        ch.org_id, ch.id, "https://hooks.slack.com/services/T0/B0/SECRET"
    )
    db_session.add(ch)
    db_session.commit()

    from app.services.owner_digest import OwnerDigestService

    app.dependency_overrides[get_attribution_service] = lambda: attr_svc
    app.dependency_overrides[get_owner_digest_service] = lambda: OwnerDigestService(
        notifications=notif_svc
    )
    try:
        # 3. Refresh attribution & check Owners API reconciled billed + variance + 100% coverage
        ref = client.post(f"/api/v1/accounts/{acct_id}/attribution/refresh", headers=headers)
        assert ref.status_code == 200

        owners_resp = client.get(f"/api/v1/accounts/{acct_id}/owners", headers=headers).json()
        by_owner = {o["owner"]: o for o in owners_resp["items"]}
        assert {"cg-attr-alice", "cg-attr-bob", "cg-attr-carol", "cg-attr-dave"}.issubset(
            by_owner.keys()
        )
        assert float(by_owner["cg-attr-alice"]["billed_monthly_cost_usd"]) == 1.90
        assert float(by_owner["cg-attr-alice"]["variance_usd"]) == 0.10
        assert owners_resp["total_billed_cost_usd"] is not None

        # 4. Trigger Weekly Digest & verify every wasted-resource owner received a Slack message
        digest = client.post(f"/api/v1/accounts/{acct_id}/attribution/send-digest", headers=headers)
        assert digest.status_code == 200, digest.text
        assert digest.json()["owners_notified"] == 4
        assert digest.json()["deliveries_sent"] == 4
        digest_texts = [p["json"]["text"] for p in slack_payloads]
        assert any("cg-attr-bob" in t and bob_vol in t and "wasted" in t for t in digest_texts)

        # 5. Owner-scoped Remediation Policy + Pre-Action Owner Notification
        pol = client.put(
            "/api/v1/policies/delete_volume",
            headers=headers,
            json={
                "mode": "auto",
                "grace_period_days": 7,
                "min_consecutive_scans": 2,
                "allow_medium_high_auto": False,
                "max_actions_per_run": 10,
                "max_savings_per_run_usd": "500.00",
                "scoped_owners": ["cg-attr-bob"],
                "notify_owner_before_auto": True,
            },
        )
        assert pol.status_code == 200, pol.text
        assert pol.json()["scoped_owners"] == ["cg-attr-bob"]

        slack_payloads.clear()
        account_row = db_session.query(AWSAccount).filter_by(id=uuid.UUID(acct_id)).one()
        rem_runner = RemediationRunnerService(
            kms=kms,
            sts=AwsStsService(sts_client=aws_mocks["sts"]),
            notifications=notif_svc,
        )
        eval_results = rem_runner.evaluate_account_findings(
            db_session, account=account_row, actor_user_id=None, execute_auto=True
        )
        by_res_eval = {(r["action_type"], r["resource_id"]): r for r in eval_results}

        # Bob auto-remediates + alerts owner; Alice & Dave skipped by owner scope
        assert by_res_eval[("delete_volume", bob_vol)]["outcome"] == "auto_remediate"
        assert by_res_eval[("delete_volume", alice_vol)]["outcome"] == "notify"
        assert "scoped_owners" in by_res_eval[("delete_volume", alice_vol)]["reason"]
        assert by_res_eval[("delete_volume", dave_vol)]["outcome"] == "notify"
        assert any(
            "Pre-Action Notice" in p["json"]["text"] and "cg-attr-bob" in p["json"]["text"]
            for p in slack_payloads
        )
    finally:
        app.dependency_overrides.pop(get_attribution_service, None)
        app.dependency_overrides.pop(get_owner_digest_service, None)
        _ = get_settings()
