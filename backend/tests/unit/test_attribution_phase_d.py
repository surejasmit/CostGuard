import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from botocore.exceptions import ClientError

from app.models.attribution import OwnerMapping
from app.models.finding import Finding, FindingStatus, RiskLevel
from app.models.remediation_policy import PolicyMode, RemediationPolicy
from app.policy.engine import DecisionOutcome, PolicyEngine
from app.scanners.base import ScanContext
from app.services.cost_explorer import CostExplorerReconciliationService
from app.services.pricing import PricingService


class _FakeCeClient:
    def __init__(self, *, groups_by_key=None, raise_code: str | None = None) -> None:
        self._groups_by_key = groups_by_key or {}
        self._raise_code = raise_code
        self.calls: list[dict] = []

    def get_cost_and_usage(self, **kwargs):
        self.calls.append(kwargs)
        if self._raise_code:
            raise ClientError(
                {"Error": {"Code": self._raise_code, "Message": "CE Error"}},
                "GetCostAndUsage",
            )
        tag_key = kwargs["GroupBy"][0]["Key"]
        return {"ResultsByTime": [{"Groups": self._groups_by_key.get(tag_key, [])}]}


class _FakeCeSession:
    def __init__(self, ce_client: _FakeCeClient) -> None:
        self._ce = ce_client

    def client(self, service: str, region_name: str = "us-east-1", **kwargs):
        if service == "ce":
            assert region_name == "us-east-1"
            return self._ce
        raise RuntimeError(f"Unexpected service {service}")


def test_cost_explorer_reconciliation_parsing_aliases_and_errors() -> None:
    now = datetime(2026, 12, 18, 10, 0, tzinfo=UTC)
    acct_id = uuid.uuid4()
    org_id = uuid.uuid4()
    mappings = {
        "alice-cli": OwnerMapping(
            org_id=org_id,
            account_id=acct_id,
            raw_identity="alice-cli",
            display_name="Alice Chen",
            team="Core",
        )
    }

    ce_client = _FakeCeClient(
        groups_by_key={
            "Owner": [
                {
                    "Keys": ["Owner$alice-cli"],
                    "Metrics": {"UnblendedCost": {"Amount": "14.80", "Unit": "USD"}},
                },
                {
                    "Keys": ["Owner$bob"],
                    "Metrics": {"UnblendedCost": {"Amount": "8.15", "Unit": "USD"}},
                },
                {
                    "Keys": ["Owner$"],
                    "Metrics": {"UnblendedCost": {"Amount": "3.65", "Unit": "USD"}},
                },
            ]
        }
    )
    ctx = ScanContext(
        aws_account_id="123456789012",
        session=_FakeCeSession(ce_client),
        pricing=PricingService(enable_remote_api=False),
        now=now,
    )
    svc = CostExplorerReconciliationService()
    billed, meta = svc.fetch_monthly_billed_by_owner(
        ctx,
        tag_keys=["Owner", "aws:createdBy"],
        mappings=mappings,
        as_of_date=date(2026, 12, 18),
    )
    assert meta["status"] == "reconciled"
    assert meta["tag_key"] == "Owner"
    assert billed["Alice Chen"] == Decimal("14.80")
    assert billed["bob"] == Decimal("8.15")
    assert billed["Unattributed"] == Decimal("3.65")

    # AccessDeniedException degrades gracefully
    denied_ctx = ScanContext(
        aws_account_id="123456789012",
        session=_FakeCeSession(_FakeCeClient(raise_code="AccessDeniedException")),
        pricing=PricingService(enable_remote_api=False),
        now=now,
    )
    billed_denied, meta_denied = svc.fetch_monthly_billed_by_owner(
        denied_ctx, tag_keys=["Owner"], as_of_date=date(2026, 12, 18)
    )
    assert billed_denied == {}
    assert meta_denied["status"] == "access_denied"

    # Unactivated cost-allocation tag returns informative guidance
    empty_ctx = ScanContext(
        aws_account_id="123456789012",
        session=_FakeCeSession(_FakeCeClient(groups_by_key={"Owner": []})),
        pricing=PricingService(enable_remote_api=False),
        now=now,
    )
    billed_empty, meta_empty = svc.fetch_monthly_billed_by_owner(
        empty_ctx, tag_keys=["Owner"], as_of_date=date(2026, 12, 18)
    )
    assert billed_empty == {}
    assert meta_empty["status"] == "no_active_billing_tag"


def test_policy_engine_scoped_owners_enforcement() -> None:
    now = datetime(2026, 12, 18, 10, 0, tzinfo=UTC)
    org_id = uuid.uuid4()
    finding = Finding(
        org_id=org_id,
        aws_account_id=uuid.uuid4(),
        resource_id="vol-123",
        region="us-east-1",
        resource_type="ebs_volume",
        reason="Unattached volume",
        tags={},
        estimated_monthly_savings_usd=Decimal("8.00"),
        risk_level=RiskLevel.LOW,
        recommended_action="delete_volume",
        status=FindingStatus.OPEN,
        consecutive_scans=3,
        first_seen_at=now - timedelta(days=10),
        last_seen_at=now,
    )
    policy = RemediationPolicy(
        org_id=org_id,
        action_type="delete_volume",
        mode=PolicyMode.AUTO,
        grace_period_days=7,
        min_consecutive_scans=2,
        allow_medium_high_auto=False,
        max_actions_per_run=10,
        max_savings_per_run_usd=Decimal("500.00"),
        excluded_tags={"costguard:ignore": "true"},
        excluded_resource_ids=[],
        scoped_owners=["cg-attr-bob", "cg-attr-dave"],
        notify_owner_before_auto=True,
    )
    engine = PolicyEngine()

    # Non-allowlisted or unattributed owner stays NOTIFY
    dec_alice = engine.evaluate_finding(finding, policy, owner="cg-attr-alice", now=now)
    assert dec_alice.outcome == DecisionOutcome.NOTIFY
    assert "scoped_owners" in dec_alice.reason

    dec_none = engine.evaluate_finding(finding, policy, owner=None, now=now)
    assert dec_none.outcome == DecisionOutcome.NOTIFY

    # Allowlisted owner (case-insensitive) proceeds to AUTO_REMEDIATE
    dec_bob = engine.evaluate_finding(finding, policy, owner="CG-Attr-Bob", now=now)
    assert dec_bob.outcome == DecisionOutcome.AUTO_REMEDIATE
    assert dec_bob.guardrails["attributed_owner"] == "CG-Attr-Bob"
