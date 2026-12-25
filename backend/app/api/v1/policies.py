from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.session import get_db
from app.models.remediation_policy import PolicyMode, RemediationPolicy
from app.models.user import User, UserRole
from app.policy.engine import SUPPORTED_REMEDIATION_ACTIONS
from app.schemas.policies import PolicyResponse, UpsertPolicyRequest
from app.services.audit import record_audit_event
from app.services.cache import api_cache, invalidate_org_cache
from app.services.entitlements import Feature, require_feature

router = APIRouter(prefix="/policies", tags=["policies"])


@router.get("", response_model=list[PolicyResponse])
def list_policies(
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN, UserRole.VIEWER)),
    db: Session = Depends(get_db),
) -> list[PolicyResponse]:
    cache_key = f"org:{current_user.org_id}:policies"
    cached = api_cache.get(cache_key)
    if cached is not None:
        return cached
    rows = [
        PolicyResponse.model_validate(p)
        for p in db.scalars(
            select(RemediationPolicy)
            .where(RemediationPolicy.org_id == current_user.org_id)
            .order_by(RemediationPolicy.action_type)
        )
    ]
    api_cache.set(cache_key, rows, ttl_seconds=20.0)
    return rows


@router.put("/{action_type}", response_model=PolicyResponse)
def upsert_policy(
    action_type: str,
    payload: UpsertPolicyRequest,
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> RemediationPolicy:
    if action_type not in SUPPORTED_REMEDIATION_ACTIONS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Unsupported action_type '{action_type}'. Allowed: {SUPPORTED_REMEDIATION_ACTIONS}"
            ),
        )

    excluded_tags = dict(payload.excluded_tags)
    excluded_tags.setdefault("costguard:ignore", "true")

    scoped_owners = [s.strip() for s in payload.scoped_owners if s.strip()]
    if payload.mode == PolicyMode.AUTO:
        require_feature(db, current_user.org_id, Feature.AUTO_MODE)
    if scoped_owners:
        require_feature(db, current_user.org_id, Feature.OWNER_SCOPED_POLICIES)

    policy = db.scalar(
        select(RemediationPolicy).where(
            RemediationPolicy.org_id == current_user.org_id,
            RemediationPolicy.action_type == action_type,
        )
    )
    if policy:
        policy.mode = payload.mode
        policy.grace_period_days = payload.grace_period_days
        policy.min_consecutive_scans = payload.min_consecutive_scans
        policy.allow_medium_high_auto = payload.allow_medium_high_auto
        policy.max_actions_per_run = payload.max_actions_per_run
        policy.max_savings_per_run_usd = payload.max_savings_per_run_usd
        policy.excluded_tags = excluded_tags
        policy.excluded_resource_ids = payload.excluded_resource_ids
        policy.scoped_owners = scoped_owners
        policy.notify_owner_before_auto = payload.notify_owner_before_auto
        audit_action = "policy.updated"
    else:
        policy = RemediationPolicy(
            org_id=current_user.org_id,
            action_type=action_type,
            mode=payload.mode,
            grace_period_days=payload.grace_period_days,
            min_consecutive_scans=payload.min_consecutive_scans,
            allow_medium_high_auto=payload.allow_medium_high_auto,
            max_actions_per_run=payload.max_actions_per_run,
            max_savings_per_run_usd=payload.max_savings_per_run_usd,
            excluded_tags=excluded_tags,
            excluded_resource_ids=payload.excluded_resource_ids,
            scoped_owners=scoped_owners,
            notify_owner_before_auto=payload.notify_owner_before_auto,
        )
        db.add(policy)
        db.flush()
        audit_action = "policy.created"

    record_audit_event(
        db,
        org_id=current_user.org_id,
        actor_user_id=current_user.id,
        action=audit_action,
        target_type="remediation_policy",
        target_id=str(policy.id),
        details={
            "action_type": action_type,
            "mode": policy.mode.value,
            "grace_period_days": policy.grace_period_days,
            "min_consecutive_scans": policy.min_consecutive_scans,
            "scoped_owners": policy.scoped_owners,
            "notify_owner_before_auto": policy.notify_owner_before_auto,
        },
    )
    db.commit()
    db.refresh(policy)
    invalidate_org_cache(current_user.org_id)
    return policy
