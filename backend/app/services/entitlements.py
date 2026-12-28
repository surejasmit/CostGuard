import threading
import uuid
from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy import and_, func, not_, select
from sqlalchemy.orm import Session

from app.models.aws_account import AccountStatus, AWSAccount
from app.models.organization import Organization, PlanTier
from app.services.plans import (
    FEATURE_LABELS as _FEATURE_LABELS,
)
from app.services.plans import (
    PLAN_DEFINITIONS,
    Feature,
    PlanDefinition,
)

SAMPLE_AWS_ACCOUNT_ID = "000000000999"
SAMPLE_ACCOUNT_NAME = "Sample Sandbox AWS (Demo)"

_SQLITE_LOCK = threading.Lock()

__all__ = [
    "Feature",
    "PLAN_DEFINITIONS",
    "PlanDefinition",
    "SAMPLE_ACCOUNT_NAME",
    "SAMPLE_AWS_ACCOUNT_ID",
    "check_account_limit",
    "count_active_aws_accounts",
    "count_connected_aws_accounts",
    "get_org_entitlements",
    "has_feature",
    "require_feature",
    "require_test_org_plan",
    "resolve_effective_tier",
]


def _ensure_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def resolve_effective_tier(org: Organization | None, *, now: datetime | None = None) -> PlanTier:
    """Resolve the active plan tier from subscription status, period end, and grace window."""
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

    if sub_status in {"cancelled", "completed"}:
        if org.current_period_end is not None and _ensure_utc(org.current_period_end) > check_now:
            return stored_tier
        return PlanTier.STARTER

    if sub_status == "pending":
        if (
            org.grace_period_ends_at is not None
            and _ensure_utc(org.grace_period_ends_at) > check_now
        ):
            return stored_tier
        return PlanTier.STARTER

    # Halted, expired, unpaid (created, authenticated), or free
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
                f"{label} requires the {required_plan} plan "
                f"(current active plan: {plan_def.label}). "
                "Upgrade in Settings -> Billing."
            ),
        )
    return plan_def


def _is_not_sample_clause():
    return not_(
        and_(
            AWSAccount.aws_account_id == SAMPLE_AWS_ACCOUNT_ID,
            AWSAccount.name == SAMPLE_ACCOUNT_NAME,
        )
    )


def count_active_aws_accounts(
    db: Session,
    org_id: uuid.UUID,
    *,
    exclude_account_id: uuid.UUID | None = None,
) -> int:
    """Count currently linked non-sample, non-pending AWS account rows."""
    stmt = select(func.count(AWSAccount.id)).where(
        AWSAccount.org_id == org_id,
        AWSAccount.status != AccountStatus.PENDING,
        _is_not_sample_clause(),
    )
    if exclude_account_id is not None:
        stmt = stmt.where(AWSAccount.id != exclude_account_id)
    return int(db.scalar(stmt) or 0)


def count_connected_aws_accounts(
    db: Session,
    org_id: uuid.UUID,
    *,
    exclude_account_id: uuid.UUID | None = None,
) -> int:
    """Count total AWS account credits consumed by this org (persisted across disconnects)."""
    org = db.get(Organization, org_id)
    persisted_credits = int(org.account_credits_used or 0) if org else 0

    # If verifying/updating an already-counted row, exclude its own 1 credit from the pre-check.
    if exclude_account_id is not None:
        excluded = db.get(AWSAccount, exclude_account_id)
        if excluded is not None and excluded.org_id == org_id and excluded.credit_consumed:
            persisted_credits = max(0, persisted_credits - 1)

    stmt = select(func.count(AWSAccount.id)).where(
        AWSAccount.org_id == org_id,
        AWSAccount.credit_consumed.is_(False),
        AWSAccount.status == AccountStatus.CONNECTED,
        _is_not_sample_clause(),
    )
    if exclude_account_id is not None:
        stmt = stmt.where(AWSAccount.id != exclude_account_id)
    untracked = int(db.scalar(stmt) or 0)
    return persisted_credits + untracked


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
        next_plan = (
            "Growth (up to 10 accounts)"
            if plan_def.tier == PlanTier.STARTER
            else "Team (unlimited)"
        )
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=(
                f"{plan_def.label} plan allows up to {plan_def.max_aws_accounts} AWS account "
                f"connection(s) ({used} credit(s) already used; credits remain used after "
                f"disconnecting). Upgrade to {next_plan} in Settings -> Billing."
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
