from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from app.models.finding import Finding, RiskLevel
from app.models.remediation_policy import PolicyMode, RemediationPolicy
from app.services.iac_detection import format_iac_block_reason, resolve_finding_iac

SUPPORTED_REMEDIATION_ACTIONS: tuple[str, ...] = (
    "delete_volume",
    "stop_instance",
    "release_eip",
    "delete_snapshot",
    "delete_load_balancer",
    "add_s3_lifecycle",
    "abort_multipart_uploads",
)


def _ensure_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


class DecisionOutcome(StrEnum):
    OFF = "off"
    EXCLUDED = "excluded"
    NOTIFY = "notify"
    NEEDS_APPROVAL = "needs_approval"
    GRACE_PERIOD_PENDING = "grace_period_pending"
    BLAST_RADIUS_CAPPED = "blast_radius_capped"
    AUTO_REMEDIATE = "auto_remediate"


@dataclass(frozen=True)
class PolicyDecision:
    outcome: DecisionOutcome
    policy_mode: PolicyMode
    reason: str
    guardrails: dict[str, Any] = field(default_factory=dict)


def build_default_policy(org_id: Any, action_type: str) -> RemediationPolicy:
    return RemediationPolicy(
        org_id=org_id,
        action_type=action_type,
        mode=PolicyMode.NOTIFY,
        grace_period_days=7,
        min_consecutive_scans=2,
        allow_medium_high_auto=False,
        max_actions_per_run=10,
        max_savings_per_run_usd=Decimal("500.00"),
        excluded_tags={"costguard:ignore": "true"},
        excluded_resource_ids=[],
        scoped_owners=[],
        notify_owner_before_auto=True,
    )


def has_ignore_tag(
    resource_tags: dict[str, str],
    excluded_tags: dict[str, str] | None = None,
) -> tuple[bool, str | None]:
    lowered = {k.lower(): v.lower() for k, v in (resource_tags or {}).items()}
    if lowered.get("costguard:ignore") == "true":
        return True, "costguard:ignore=true"
    for key, val in (excluded_tags or {}).items():
        if lowered.get(key.lower()) == str(val).lower():
            return True, f"{key}={val}"
    return False, None


class PolicyEngine:
    """Evaluates remediation policies and mandatory safety guardrails against findings."""

    def evaluate_finding(
        self,
        finding: Finding,
        policy: RemediationPolicy | None = None,
        *,
        owner: str | None = None,
        has_remediation_role: bool = True,
        run_actions_used: int = 0,
        run_savings_used: Decimal = Decimal("0.00"),
        now: datetime | None = None,
    ) -> PolicyDecision:
        effective_policy = policy or build_default_policy(
            finding.org_id, finding.recommended_action
        )
        mode = effective_policy.mode
        eval_now = now or datetime.now(UTC)

        if finding.recommended_action not in SUPPORTED_REMEDIATION_ACTIONS:
            return PolicyDecision(
                outcome=DecisionOutcome.NOTIFY,
                policy_mode=mode,
                reason=(
                    f"Action '{finding.recommended_action}' is advisory-only (no auto-remediator)"
                ),
            )

        if mode == PolicyMode.OFF:
            return PolicyDecision(
                outcome=DecisionOutcome.OFF,
                policy_mode=mode,
                reason=f"Policy mode for '{finding.recommended_action}' is OFF",
            )

        tag_excluded, matched_tag = has_ignore_tag(finding.tags, effective_policy.excluded_tags)
        if tag_excluded:
            return PolicyDecision(
                outcome=DecisionOutcome.EXCLUDED,
                policy_mode=mode,
                reason=f"Excluded by resource tag ({matched_tag})",
                guardrails={"excluded_by": "tag", "matched_tag": matched_tag},
            )

        if finding.resource_id in (effective_policy.excluded_resource_ids or []):
            return PolicyDecision(
                outcome=DecisionOutcome.EXCLUDED,
                policy_mode=mode,
                reason=f"Excluded by resource allowlist ({finding.resource_id})",
                guardrails={"excluded_by": "resource_id"},
            )

        iac_info = resolve_finding_iac(finding.tags, finding.evidence)
        if iac_info and iac_info.get("managed"):
            return PolicyDecision(
                outcome=DecisionOutcome.NOTIFY,
                policy_mode=mode,
                reason=format_iac_block_reason(iac_info),
                guardrails={
                    "iac_managed": True,
                    "iac_provider": iac_info.get("provider"),
                    "iac_source": iac_info.get("source"),
                    "fix_in_code": True,
                },
            )

        if mode == PolicyMode.NOTIFY:
            return PolicyDecision(
                outcome=DecisionOutcome.NOTIFY,
                policy_mode=mode,
                reason="Policy mode is NOTIFY; alert only without creating remediation action",
            )

        if mode == PolicyMode.APPROVAL:
            return PolicyDecision(
                outcome=DecisionOutcome.NEEDS_APPROVAL,
                policy_mode=mode,
                reason="Policy requires explicit human approval before remediation",
            )

        # AUTO mode mandatory guardrails
        scoped_owners = [
            s.strip().lower()
            for s in (getattr(effective_policy, "scoped_owners", None) or [])
            if s.strip()
        ]
        if scoped_owners:
            normalized_owner = (owner or "").strip().lower()
            if not normalized_owner or normalized_owner not in scoped_owners:
                return PolicyDecision(
                    outcome=DecisionOutcome.NOTIFY,
                    policy_mode=mode,
                    reason=(
                        f"Owner '{owner or 'Unattributed'}' is outside policy scoped_owners "
                        "allowlist; skipping auto-remediation"
                    ),
                    guardrails={
                        "scoped_owners_enforced": True,
                        "attributed_owner": owner or "Unattributed",
                    },
                )

        if not has_remediation_role:
            return PolicyDecision(
                outcome=DecisionOutcome.NOTIFY,
                policy_mode=mode,
                reason="Account has no CostGuardRemediationRole configured",
                guardrails={"remediation_role_configured": False},
            )

        if finding.risk_level != RiskLevel.LOW and not effective_policy.allow_medium_high_auto:
            return PolicyDecision(
                outcome=DecisionOutcome.NEEDS_APPROVAL,
                policy_mode=mode,
                reason=(
                    f"Risk level '{finding.risk_level.value}' requires manual approval "
                    "(only low-risk findings run AUTO by default)"
                ),
                guardrails={"risk_level": finding.risk_level.value},
            )

        age_days = max(0, (eval_now - _ensure_utc(finding.first_seen_at)).days)
        if (
            age_days < effective_policy.grace_period_days
            or finding.consecutive_scans < effective_policy.min_consecutive_scans
        ):
            return PolicyDecision(
                outcome=DecisionOutcome.GRACE_PERIOD_PENDING,
                policy_mode=mode,
                reason=(
                    f"Grace period not met: age {age_days}d/{effective_policy.grace_period_days}d, "
                    f"scans {finding.consecutive_scans}/{effective_policy.min_consecutive_scans}"
                ),
                guardrails={
                    "age_days": age_days,
                    "required_days": effective_policy.grace_period_days,
                    "consecutive_scans": finding.consecutive_scans,
                    "required_scans": effective_policy.min_consecutive_scans,
                },
            )

        projected_actions = run_actions_used + 1
        projected_savings = run_savings_used + finding.estimated_monthly_savings_usd
        if (
            projected_actions > effective_policy.max_actions_per_run
            or projected_savings > effective_policy.max_savings_per_run_usd
        ):
            return PolicyDecision(
                outcome=DecisionOutcome.BLAST_RADIUS_CAPPED,
                policy_mode=mode,
                reason=(
                    f"Blast-radius cap reached: actions {projected_actions}/"
                    f"{effective_policy.max_actions_per_run}, impact "
                    f"${projected_savings}/${effective_policy.max_savings_per_run_usd}"
                ),
                guardrails={
                    "run_actions_used": run_actions_used,
                    "max_actions_per_run": effective_policy.max_actions_per_run,
                    "projected_savings_usd": float(projected_savings),
                    "max_savings_per_run_usd": float(effective_policy.max_savings_per_run_usd),
                },
            )

        return PolicyDecision(
            outcome=DecisionOutcome.AUTO_REMEDIATE,
            policy_mode=mode,
            reason="All guardrails passed; eligible for automatic remediation",
            guardrails={
                "age_days": age_days,
                "consecutive_scans": finding.consecutive_scans,
                "risk_level": finding.risk_level.value,
                **({"attributed_owner": owner} if owner else {}),
            },
        )
