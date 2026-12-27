from dataclasses import dataclass
from enum import StrEnum

from app.models.organization import PlanTier

SUBSCRIPTION_GRACE_DAYS = 3


class Feature(StrEnum):
    SCHEDULED_SCANS = "scheduled_scans"
    SLACK_ALERTS = "slack_alerts"
    APPROVAL_QUEUE = "approval_queue"
    AUTO_MODE = "auto_mode"
    OWNER_SCOPED_POLICIES = "owner_scoped_policies"
    WEEKLY_DIGESTS = "weekly_digests"
    COST_EXPLORER_RECONCILIATION = "cost_explorer_reconciliation"
    TEAM_ROLES = "team_roles"


@dataclass(frozen=True)
class PlanDefinition:
    tier: PlanTier
    label: str
    max_aws_accounts: int | None
    features: frozenset[Feature]
    bullets: tuple[str, ...]
    monthly_inr: int
    annual_inr_per_month: int
    annual_inr_total: int
    monthly_usd: int
    annual_usd_per_month: int
    annual_usd_total: int


_GROWTH_FEATURES = frozenset(
    {
        Feature.SCHEDULED_SCANS,
        Feature.SLACK_ALERTS,
        Feature.APPROVAL_QUEUE,
        Feature.AUTO_MODE,
    }
)

_TEAM_FEATURES = _GROWTH_FEATURES | frozenset(
    {
        Feature.OWNER_SCOPED_POLICIES,
        Feature.WEEKLY_DIGESTS,
        Feature.COST_EXPLORER_RECONCILIATION,
        Feature.TEAM_ROLES,
    }
)

PLAN_DEFINITIONS: dict[PlanTier, PlanDefinition] = {
    PlanTier.STARTER: PlanDefinition(
        tier=PlanTier.STARTER,
        label="Starter",
        max_aws_accounts=1,
        features=frozenset(),
        bullets=(
            "1 connected AWS account (sample data never counts)",
            "All 11 checks across enabled AWS regions",
            "Owner attribution, dry-run preview & 30-day audit log",
        ),
        monthly_inr=0,
        annual_inr_per_month=0,
        annual_inr_total=0,
        monthly_usd=0,
        annual_usd_per_month=0,
        annual_usd_total=0,
    ),
    PlanTier.GROWTH: PlanDefinition(
        tier=PlanTier.GROWTH,
        label="Growth",
        max_aws_accounts=10,
        features=_GROWTH_FEATURES,
        bullets=(
            "Up to 10 connected AWS accounts",
            "Daily/weekly scheduled scans & Slack alerts",
            "Approval queue, guarded AUTO mode & EBS rollback",
        ),
        monthly_inr=4100,
        annual_inr_per_month=3299,
        annual_inr_total=39588,
        monthly_usd=49,
        annual_usd_per_month=39,
        annual_usd_total=468,
    ),
    PlanTier.TEAM: PlanDefinition(
        tier=PlanTier.TEAM,
        label="Team",
        max_aws_accounts=None,
        features=_TEAM_FEATURES,
        bullets=(
            "Unlimited AWS accounts",
            "Owner-scoped policy blast caps & weekly digests",
            "Cost Explorer variance sync & Admin/Viewer roles",
        ),
        monthly_inr=12500,
        annual_inr_per_month=9999,
        annual_inr_total=119988,
        monthly_usd=149,
        annual_usd_per_month=119,
        annual_usd_total=1428,
    ),
}

PLAN_PRICING: dict[PlanTier, dict[str, int]] = {
    tier: {
        "monthly_inr": p.monthly_inr,
        "annual_inr_per_month": p.annual_inr_per_month,
        "annual_inr_total": p.annual_inr_total,
        "monthly_usd": p.monthly_usd,
        "annual_usd_per_month": p.annual_usd_per_month,
        "annual_usd_total": p.annual_usd_total,
    }
    for tier, p in PLAN_DEFINITIONS.items()
}

FEATURE_LABELS: dict[Feature, tuple[str, str]] = {
    Feature.SCHEDULED_SCANS: ("Scheduled scans", "Growth"),
    Feature.SLACK_ALERTS: ("Slack alert channels", "Growth"),
    Feature.APPROVAL_QUEUE: ("Remediation approval queue and execution", "Growth"),
    Feature.AUTO_MODE: ("Guarded AUTO policy execution", "Growth"),
    Feature.OWNER_SCOPED_POLICIES: ("Owner-scoped policy limits", "Team"),
    Feature.WEEKLY_DIGESTS: ("Weekly owner cost digests", "Team"),
    Feature.COST_EXPLORER_RECONCILIATION: ("AWS Cost Explorer reconciliation", "Team"),
    Feature.TEAM_ROLES: ("Admin and Viewer workspace roles", "Team"),
}
