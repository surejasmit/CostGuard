import threading
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum

from fastapi import HTTPException, status
from sqlalchemy import and_, func, not_, select
from sqlalchemy.orm import Session

from app.models.aws_account import AccountStatus, AWSAccount
from app.models.organization import Organization, PlanTier

SAMPLE_AWS_ACCOUNT_ID = "000000000999"
SAMPLE_ACCOUNT_NAME = "Sample Sandbox AWS (Demo)"

_SQLITE_LOCK = threading.Lock()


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
    ),
    PlanTier.GROWTH: PlanDefinition(
        tier=PlanTier.GROWTH,
        label="Growth",
        max_aws_accounts=10,
        features=_GROWTH_FEATURES,
    ),
    PlanTier.TEAM: PlanDefinition(
        tier=PlanTier.TEAM,
        label="Team",
        max_aws_accounts=None,
        features=_TEAM_FEATURES,
    ),
}

_FEATURE_LABELS: dict[Feature, tuple[str, str]] = {
    Feature.SCHEDULED_SCANS: ("Scheduled scans", "Growth"),
    Feature.SLACK_ALERTS: ("Slack alert channels", "Growth"),
    Feature.APPROVAL_QUEUE: ("Remediation approval queue and execution", "Growth"),
    Feature.AUTO_MODE: ("Guarded AUTO policy execution", "Growth"),
    Feature.OWNER_SCOPED_POLICIES: ("Owner-scoped policy limits", "Team"),
    Feature.WEEKLY_DIGESTS: ("Weekly owner cost digests", "Team"),
    Feature.COST_EXPLORER_RECONCILIATION: ("AWS Cost Explorer reconciliation", "Team"),
    Feature.TEAM_ROLES: ("Admin and Viewer workspace roles", "Team"),
}


def _ensure_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def resolve_effective_tier(org: Organization | None, *, now: datetime | None = None) -> PlanTier:
    """Resolve the active plan tier from subscription status and current_period_end."""
    if org is None:
        return PlanTier.STARTER

    try:
        stored_tier = PlanTier(org.plan)
    except ValueError:
        return PlanTier.STARTER

    if stored_tier == PlanTier.STARTER:
        return PlanTier.STARTER

    sub_status = (org.subscription_status or "free").lower()
    check_now = now or datetime.now(UTC)

    if sub_status == "active":
        if org.current_period_end is None or _ensure_utc(org.current_period_end) > check_now:
            return stored_tier
        return PlanTier.STARTER

    if sub_status == "cancelled":
        if org.current_period_end is not None and _ensure_utc(org.current_period_end) > check_now:
            return stored_tier
        return PlanTier.STARTER

    # Failed payment states (pending, halted), unpaid (created, authenticated), or expired/free
    return PlanTier.STARTER


def get_org_entitlements(
    db: Session, org_id: uuid.UUID, *, lock: bool = False, now: datetime | None = None
) -> tuple[Organization, PlanDefinition]:
    stmt = select(Organization).where(Organization.id == org_id)
    if lock:
        stmt = stmt.with_for_update()
    org = db.scalar(stmt)
    if org is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")
    effective = resolve_effective_tier(org, now=now)
    return org, PLAN_DEFINITIONS[effective]


def has_feature(db: Session, org_id: uuid.UUID, feature: Feature) -> bool:
    org = db.get(Organization, org_id)
    tier = resolve_effective_tier(org)
    return feature in PLAN_DEFINITIONS[tier].features


def require_feature(db: Session, org_id: uuid.UUID, feature: Feature) -> PlanDefinition:
    _, plan_def = get_org_entitlements(db, org_id)
    if feature not in plan_def.features:
        label, required_plan = _FEATURE_LABELS[feature]
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=(
                f"{label} requires the {required_plan} plan (current active plan: {plan_def.label}). "
                "Upgrade in Settings -> Billing."
            ),
        )
    return plan_def


def count_connected_aws_accounts(
    db: Session,
    org_id: uuid.UUID,
    *,
    exclude_account_id: uuid.UUID | None = None,
) -> int:
    stmt = select(func.count(AWSAccount.id)).where(
        AWSAccount.org_id == org_id,
        AWSAccount.status != AccountStatus.PENDING,
        not_(
            and_(
                AWSAccount.aws_account_id == SAMPLE_AWS_ACCOUNT_ID,
                AWSAccount.name == SAMPLE_ACCOUNT_NAME,
            )
        ),
    )
    if exclude_account_id is not None:
        stmt = stmt.where(AWSAccount.id != exclude_account_id)
    return int(db.scalar(stmt) or 0)


def check_account_limit(
    db: Session,
    org_id: uuid.UUID,
    *,
    exclude_account_id: uuid.UUID | None = None,
    lock: bool = True,
) -> int:
    """Enforce connected AWS account quota using a row lock on Organization to avoid races."""
    dialect_name = db.bind.dialect.name if db.bind is not None else ""
    if lock and dialect_name == "sqlite":
        with _SQLITE_LOCK:
            return _check_account_limit_inner(
                db, org_id, exclude_account_id=exclude_account_id, lock=False
            )
    return _check_account_limit_inner(
        db, org_id, exclude_account_id=exclude_account_id, lock=lock
    )


def _check_account_limit_inner(
    db: Session,
    org_id: uuid.UUID,
    *,
    exclude_account_id: uuid.UUID | None,
    lock: bool,
) -> int:
    _, plan_def = get_org_entitlements(db, org_id, lock=lock)
    used = count_connected_aws_accounts(db, org_id, exclude_account_id=exclude_account_id)
    if plan_def.max_aws_accounts is not None and used >= plan_def.max_aws_accounts:
        next_plan = "Growth (up to 10 accounts)" if plan_def.tier == PlanTier.STARTER else "Team (unlimited)"
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=(
                f"{plan_def.label} plan allows up to {plan_def.max_aws_accounts} connected AWS "
                f"account(s) ({used} connected). Upgrade to {next_plan} in Settings -> Billing."
            ),
        )
    return used


def require_test_org_plan(db: Session, org_id: uuid.UUID, tier: PlanTier) -> None:
    """Helper only for tests/seed scripts to set an org plan directly."""
    org = db.get(Organization, org_id)
    if org:
        org.plan = tier.value
        org.subscription_status = "active" if tier != PlanTier.STARTER else "free"
        db.flush()
