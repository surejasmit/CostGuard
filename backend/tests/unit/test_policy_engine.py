import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.models.finding import Finding, FindingStatus, RiskLevel
from app.models.remediation_policy import PolicyMode, RemediationPolicy
from app.policy.engine import DecisionOutcome, PolicyEngine


def _make_finding(
    *,
    action: str = "delete_volume",
    risk: RiskLevel = RiskLevel.LOW,
    savings: str = "20.00",
    consecutive_scans: int = 3,
    age_days: int = 10,
    tags: dict[str, str] | None = None,
    resource_id: str = "vol-0123456789abcdef0",
) -> Finding:
    now = datetime.now(UTC)
    return Finding(
        id=uuid.uuid4(),
        org_id=uuid.uuid4(),
        aws_account_id=uuid.uuid4(),
        resource_id=resource_id,
        region="us-east-1",
        resource_type="ebs_volume",
        reason="Unattached volume",
        evidence={},
        tags=tags or {},
        estimated_monthly_savings_usd=Decimal(savings),
        risk_level=risk,
        recommended_action=action,
        status=FindingStatus.OPEN,
        consecutive_scans=consecutive_scans,
        first_seen_at=now - timedelta(days=age_days),
        last_seen_at=now,
    )


def _make_policy(
    *,
    mode: PolicyMode = PolicyMode.AUTO,
    grace_days: int = 7,
    min_scans: int = 2,
    allow_med_high: bool = False,
    max_actions: int = 5,
    max_savings: str = "100.00",
    excluded_tags: dict[str, str] | None = None,
    excluded_ids: list[str] | None = None,
) -> RemediationPolicy:
    return RemediationPolicy(
        org_id=uuid.uuid4(),
        action_type="delete_volume",
        mode=mode,
        grace_period_days=grace_days,
        min_consecutive_scans=min_scans,
        allow_medium_high_auto=allow_med_high,
        max_actions_per_run=max_actions,
        max_savings_per_run_usd=Decimal(max_savings),
        excluded_tags=excluded_tags or {"costguard:ignore": "true"},
        excluded_resource_ids=excluded_ids or [],
    )


def test_policy_modes_off_notify_approval_and_auto() -> None:
    engine = PolicyEngine()
    finding = _make_finding()

    assert (
        engine.evaluate_finding(finding, _make_policy(mode=PolicyMode.OFF)).outcome
        == DecisionOutcome.OFF
    )
    assert (
        engine.evaluate_finding(finding, _make_policy(mode=PolicyMode.NOTIFY)).outcome
        == DecisionOutcome.NOTIFY
    )
    assert (
        engine.evaluate_finding(finding, _make_policy(mode=PolicyMode.APPROVAL)).outcome
        == DecisionOutcome.NEEDS_APPROVAL
    )
    assert (
        engine.evaluate_finding(finding, _make_policy(mode=PolicyMode.AUTO)).outcome
        == DecisionOutcome.AUTO_REMEDIATE
    )


def test_tag_and_resource_id_exclusions() -> None:
    engine = PolicyEngine()
    policy = _make_policy(
        excluded_tags={"env": "critical"},
        excluded_ids=["vol-keep-me"],
    )

    # Mandatory costguard:ignore=true applies even when not explicitly in policy.excluded_tags
    f_ignore = _make_finding(tags={"CostGuard:Ignore": "true"})
    assert engine.evaluate_finding(f_ignore, policy).outcome == DecisionOutcome.EXCLUDED

    f_custom_tag = _make_finding(tags={"env": "critical"})
    assert engine.evaluate_finding(f_custom_tag, policy).outcome == DecisionOutcome.EXCLUDED

    f_allowlist = _make_finding(resource_id="vol-keep-me")
    assert engine.evaluate_finding(f_allowlist, policy).outcome == DecisionOutcome.EXCLUDED


def test_risk_level_guardrail_blocks_medium_high_auto_by_default() -> None:
    engine = PolicyEngine()
    med_finding = _make_finding(risk=RiskLevel.MEDIUM)

    dec_default = engine.evaluate_finding(med_finding, _make_policy(allow_med_high=False))
    assert dec_default.outcome == DecisionOutcome.NEEDS_APPROVAL

    dec_override = engine.evaluate_finding(med_finding, _make_policy(allow_med_high=True))
    assert dec_override.outcome == DecisionOutcome.AUTO_REMEDIATE


def test_grace_period_guardrail_requires_age_and_consecutive_scans() -> None:
    engine = PolicyEngine()
    policy = _make_policy(grace_days=7, min_scans=3)

    too_young = _make_finding(age_days=3, consecutive_scans=4)
    assert (
        engine.evaluate_finding(too_young, policy).outcome == DecisionOutcome.GRACE_PERIOD_PENDING
    )

    too_few_scans = _make_finding(age_days=10, consecutive_scans=2)
    assert (
        engine.evaluate_finding(too_few_scans, policy).outcome
        == DecisionOutcome.GRACE_PERIOD_PENDING
    )

    eligible = _make_finding(age_days=7, consecutive_scans=3)
    assert engine.evaluate_finding(eligible, policy).outcome == DecisionOutcome.AUTO_REMEDIATE


def test_blast_radius_and_missing_role_guardrails() -> None:
    engine = PolicyEngine()
    policy = _make_policy(max_actions=2, max_savings="50.00")
    finding = _make_finding(savings="30.00")

    # Exceeds max actions
    d_actions = engine.evaluate_finding(finding, policy, run_actions_used=2)
    assert d_actions.outcome == DecisionOutcome.BLAST_RADIUS_CAPPED

    # Exceeds max USD savings per run
    d_usd = engine.evaluate_finding(
        finding, policy, run_actions_used=1, run_savings_used=Decimal("25.00")
    )
    assert d_usd.outcome == DecisionOutcome.BLAST_RADIUS_CAPPED

    # Missing remediation role downgrades to NOTIFY
    d_no_role = engine.evaluate_finding(finding, policy, has_remediation_role=False)
    assert d_no_role.outcome == DecisionOutcome.NOTIFY
