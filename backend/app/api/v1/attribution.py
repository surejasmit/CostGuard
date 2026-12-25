import uuid
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import (
    get_attribution_service,
    get_owner_digest_service,
    get_sqs_service,
    require_roles,
)
from app.core.config import get_settings
from app.core.middleware import limiter
from app.db.session import get_db
from app.models.attribution import (
    OwnerCostDaily,
    OwnerMapping,
    OwnerType,
    ResourceAttribution,
)
from app.models.aws_account import AccountStatus, AWSAccount
from app.models.finding import Finding, FindingStatus
from app.models.user import User, UserRole
from app.schemas.attribution import (
    AttributedResourceItem,
    AttributionBreakdownBucket,
    AttributionRefreshRequest,
    AttributionRefreshResponse,
    AttributionSettingsResponse,
    AttributionSummaryResponse,
    CreateOwnerMappingRequest,
    LinkedFindingSummary,
    OwnerCostItem,
    OwnerDailyPoint,
    OwnerDigestRequest,
    OwnerDigestResponse,
    OwnerMappingResponse,
    OwnerResourcesResponse,
    OwnersListResponse,
    UpdateAttributionSettingsRequest,
    UpdateOwnerMappingRequest,
)
from app.services.attribution import UNATTRIBUTED_OWNER, CostAttributionService
from app.services.audit import record_audit_event
from app.services.cache import api_cache, hash_cache_key, invalidate_org_cache
from app.services.entitlements import Feature, require_feature
from app.services.owner_digest import OwnerDigestService
from app.services.sqs_queue import SqsQueueService

router = APIRouter(prefix="/accounts/{account_id}", tags=["cost-attribution"])


def _pct(part: int | Decimal, whole: int | Decimal) -> Decimal:
    if not whole or Decimal(whole) == Decimal("0"):
        return Decimal("0.00")
    return ((Decimal(part) / Decimal(whole)) * Decimal("100")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )


def _get_org_account(db: Session, *, org_id: uuid.UUID, account_id: uuid.UUID) -> AWSAccount:
    account = db.scalar(
        select(AWSAccount).where(AWSAccount.id == account_id, AWSAccount.org_id == org_id)
    )
    if not account:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="AWS account not found")
    return account


@router.post("/attribution/refresh", response_model=AttributionRefreshResponse)
@limiter.limit("20/minute")
def refresh_attribution(
    request: Request,
    account_id: uuid.UUID,
    payload: AttributionRefreshRequest | None = None,
    async_mode: bool | None = Query(default=None),
    x_idempotency_key: str | None = Header(default=None),
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
    service: CostAttributionService = Depends(get_attribution_service),
    sqs: SqsQueueService = Depends(get_sqs_service),
) -> AttributionRefreshResponse:
    if x_idempotency_key:
        idem_key = f"idem:{current_user.org_id}:attr_refresh:{account_id}:{x_idempotency_key}"
        cached = api_cache.get(idem_key)
        if cached is not None:
            return cached

    account = _get_org_account(db, org_id=current_user.org_id, account_id=account_id)
    if not account.role_arn_encrypted or account.status == AccountStatus.PENDING:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="AWS account must be connected before attributing costs",
        )

    use_async = async_mode if async_mode is not None else get_settings().ATTRIBUTION_ASYNC_ENABLED
    regions = payload.regions if payload else None
    if use_async:
        msg_id = sqs.publish_attribution_job(
            org_id=account.org_id,
            aws_account_id=account.id,
            regions=regions,
            actor_user_id=current_user.id,
        )
        record_audit_event(
            db,
            org_id=account.org_id,
            actor_user_id=current_user.id,
            action="attribution.queued",
            target_type="aws_account",
            target_id=str(account.id),
            details={"regions": regions, "message_id": msg_id},
        )
        db.commit()
        invalidate_org_cache(current_user.org_id)
        resp = AttributionRefreshResponse(
            account_id=account.id,
            resources_inventoried=0,
            owners_count=0,
            regions_scanned=regions or [],
            refreshed_at=datetime.now(UTC),
            status="queued",
            message_id=msg_id,
        )
        if x_idempotency_key:
            api_cache.set(idem_key, resp, ttl_seconds=120.0)
        return resp

    try:
        result = service.refresh_account_attribution(
            db,
            account=account,
            actor_user_id=current_user.id,
            regions=regions,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    invalidate_org_cache(current_user.org_id)
    resp = AttributionRefreshResponse(**result)
    if x_idempotency_key:
        api_cache.set(idem_key, resp, ttl_seconds=120.0)
    return resp


@router.post("/attribution/send-digest", response_model=OwnerDigestResponse)
@limiter.limit("10/minute")
def send_owner_weekly_digest(
    request: Request,
    account_id: uuid.UUID,
    payload: OwnerDigestRequest | None = None,
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
    digest_service: OwnerDigestService = Depends(get_owner_digest_service),
) -> OwnerDigestResponse:
    require_feature(db, current_user.org_id, Feature.WEEKLY_DIGESTS)
    account = _get_org_account(db, org_id=current_user.org_id, account_id=account_id)
    result = digest_service.send_weekly_digests(
        db,
        account=account,
        actor_user_id=current_user.id,
        include_unattributed=payload.include_unattributed if payload else False,
    )
    invalidate_org_cache(current_user.org_id)
    return OwnerDigestResponse(**result)


@router.get("/owners", response_model=OwnersListResponse)
def list_account_owners(
    account_id: uuid.UUID,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN, UserRole.VIEWER)),
    db: Session = Depends(get_db),
) -> OwnersListResponse:
    cache_key = f"org:{current_user.org_id}:owners:{account_id}:{hash_cache_key(limit, offset)}"
    cached = api_cache.get(cache_key)
    if cached is not None:
        return cached

    _get_org_account(db, org_id=current_user.org_id, account_id=account_id)
    rows = list(
        db.scalars(select(ResourceAttribution).where(ResourceAttribution.account_id == account_id))
    )

    daily_rows = list(
        db.scalars(
            select(OwnerCostDaily)
            .where(OwnerCostDaily.account_id == account_id)
            .order_by(OwnerCostDaily.date.asc())
        )
    )
    trend_by_owner: dict[str, list[OwnerDailyPoint]] = {}
    for d in daily_rows:
        trend_by_owner.setdefault(d.owner, []).append(
            OwnerDailyPoint(
                date=d.date,
                estimated_cost_usd=d.estimated_cost,
                waste_cost_usd=d.waste_cost,
                billed_cost_usd=d.billed_cost,
            )
        )

    grouped: dict[str, dict] = {}
    total_est = Decimal("0.00")
    total_waste = Decimal("0.00")
    unattributed_est = Decimal("0.00")

    for r in rows:
        total_est += r.estimated_monthly_cost_usd
        total_waste += r.waste_monthly_cost_usd
        if r.owner == UNATTRIBUTED_OWNER:
            unattributed_est += r.estimated_monthly_cost_usd

        bucket = grouped.setdefault(
            r.owner,
            {
                "owner_types": set(),
                "resource_count": 0,
                "estimated": Decimal("0.00"),
                "waste": Decimal("0.00"),
            },
        )
        bucket["owner_types"].add(r.owner_type)
        bucket["resource_count"] += 1
        bucket["estimated"] += r.estimated_monthly_cost_usd
        bucket["waste"] += r.waste_monthly_cost_usd

    sorted_owners = sorted(
        grouped.items(),
        key=lambda item: (item[1]["estimated"], item[1]["waste"], item[0]),
        reverse=True,
    )

    page_items: list[OwnerCostItem] = []
    any_billed = False
    total_billed = Decimal("0.00")

    for owner_name, _data in sorted_owners:
        pts = trend_by_owner.get(owner_name, [])
        latest_billed = pts[-1].billed_cost_usd if pts else None
        if latest_billed is not None:
            any_billed = True
            total_billed += latest_billed

    for owner_name, data in sorted_owners[offset : offset + limit]:
        pts = trend_by_owner.get(owner_name, [])
        latest_billed = pts[-1].billed_cost_usd if pts else None
        est_cost = data["estimated"]
        variance_usd: Decimal | None = None
        variance_pct: Decimal | None = None
        if latest_billed is not None:
            variance_usd = (est_cost - latest_billed).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            if latest_billed > Decimal("0.00"):
                variance_pct = (
                    ((est_cost - latest_billed) / latest_billed) * Decimal("100")
                ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        page_items.append(
            OwnerCostItem(
                owner=owner_name,
                owner_types=sorted(data["owner_types"], key=lambda ot: ot.value),
                resource_count=data["resource_count"],
                estimated_monthly_cost_usd=est_cost,
                waste_monthly_cost_usd=data["waste"],
                billed_monthly_cost_usd=latest_billed,
                variance_usd=variance_usd,
                variance_pct=variance_pct,
                share_pct=_pct(est_cost, total_est),
                trend=pts,
            )
        )

    resp = OwnersListResponse(
        account_id=account_id,
        total=len(sorted_owners),
        limit=limit,
        offset=offset,
        total_estimated_cost_usd=total_est,
        total_waste_cost_usd=total_waste,
        total_billed_cost_usd=total_billed if any_billed else None,
        unattributed_cost_usd=unattributed_est,
        unattributed_share_pct=_pct(unattributed_est, total_est),
        items=page_items,
    )
    api_cache.set(cache_key, resp, ttl_seconds=20.0)
    return resp


@router.get("/owners/{owner}/resources", response_model=OwnerResourcesResponse)
def list_owner_resources(
    account_id: uuid.UUID,
    owner: str,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN, UserRole.VIEWER)),
    db: Session = Depends(get_db),
) -> OwnerResourcesResponse:
    _get_org_account(db, org_id=current_user.org_id, account_id=account_id)
    base_filter = (
        ResourceAttribution.account_id == account_id,
        ResourceAttribution.owner == owner,
    )
    total = db.scalar(select(func.count(ResourceAttribution.id)).where(*base_filter)) or 0
    rows = list(
        db.scalars(
            select(ResourceAttribution)
            .where(*base_filter)
            .order_by(ResourceAttribution.estimated_monthly_cost_usd.desc())
            .limit(limit)
            .offset(offset)
        )
    )

    open_findings = list(
        db.scalars(
            select(Finding).where(
                Finding.aws_account_id == account_id,
                Finding.status == FindingStatus.OPEN,
            )
        )
    )
    findings_by_key: dict[tuple[str, str], list[LinkedFindingSummary]] = {}
    for f in open_findings:
        findings_by_key.setdefault((f.region, f.resource_id), []).append(
            LinkedFindingSummary(
                id=f.id,
                resource_type=f.resource_type,
                reason=f.reason,
                risk_level=f.risk_level.value,
                estimated_monthly_savings_usd=f.estimated_monthly_savings_usd,
                recommended_action=f.recommended_action,
                status=f.status.value,
            )
        )

    items = [
        AttributedResourceItem(
            id=r.id,
            resource_id=r.resource_id,
            resource_arn=r.resource_arn,
            resource_type=r.resource_type,
            region=r.region,
            owner=r.owner,
            owner_type=OwnerType(r.owner_type),
            method=r.method,
            confidence=r.confidence,
            evidence_json=r.evidence_json,
            estimated_monthly_cost_usd=r.estimated_monthly_cost_usd,
            waste_monthly_cost_usd=r.waste_monthly_cost_usd,
            first_seen=r.first_seen,
            last_verified=r.last_verified,
            findings=findings_by_key.get((r.region, r.resource_id), []),
        )
        for r in rows
    ]
    return OwnerResourcesResponse(
        account_id=account_id,
        owner=owner,
        total=int(total),
        limit=limit,
        offset=offset,
        items=items,
    )


@router.get("/attribution/summary", response_model=AttributionSummaryResponse)
def get_attribution_summary(
    account_id: uuid.UUID,
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN, UserRole.VIEWER)),
    db: Session = Depends(get_db),
) -> AttributionSummaryResponse:
    _get_org_account(db, org_id=current_user.org_id, account_id=account_id)
    rows = list(
        db.scalars(select(ResourceAttribution).where(ResourceAttribution.account_id == account_id))
    )
    total_resources = len(rows)
    total_cost = sum((r.estimated_monthly_cost_usd for r in rows), Decimal("0.00"))
    unattributed_rows = [r for r in rows if r.owner == UNATTRIBUTED_OWNER]
    unattributed_count = len(unattributed_rows)
    attributed_count = total_resources - unattributed_count
    unattributed_cost = sum(
        (r.estimated_monthly_cost_usd for r in unattributed_rows), Decimal("0.00")
    )

    by_method_acc: dict[str, tuple[int, Decimal]] = {}
    by_conf_acc: dict[str, tuple[int, Decimal]] = {}
    for r in rows:
        m_key = r.method.value
        c_key = r.confidence.value
        m_cnt, m_cost = by_method_acc.get(m_key, (0, Decimal("0.00")))
        by_method_acc[m_key] = (m_cnt + 1, m_cost + r.estimated_monthly_cost_usd)
        c_cnt, c_cost = by_conf_acc.get(c_key, (0, Decimal("0.00")))
        by_conf_acc[c_key] = (c_cnt + 1, c_cost + r.estimated_monthly_cost_usd)

    return AttributionSummaryResponse(
        account_id=account_id,
        total_resources=total_resources,
        attributed_resources=attributed_count,
        unattributed_resources=unattributed_count,
        attributed_pct=_pct(attributed_count, total_resources),
        unattributed_pct=_pct(unattributed_count, total_resources),
        total_estimated_cost_usd=total_cost,
        unattributed_cost_usd=unattributed_cost,
        by_method=[
            AttributionBreakdownBucket(
                key=k,
                count=cnt,
                pct=_pct(cnt, total_resources),
                estimated_cost_usd=cost,
            )
            for k, (cnt, cost) in sorted(by_method_acc.items())
        ],
        by_confidence=[
            AttributionBreakdownBucket(
                key=k,
                count=cnt,
                pct=_pct(cnt, total_resources),
                estimated_cost_usd=cost,
            )
            for k, (cnt, cost) in sorted(by_conf_acc.items())
        ],
    )


@router.get("/attribution/settings", response_model=AttributionSettingsResponse)
def get_attribution_settings(
    account_id: uuid.UUID,
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN, UserRole.VIEWER)),
    db: Session = Depends(get_db),
    service: CostAttributionService = Depends(get_attribution_service),
) -> AttributionSettingsResponse:
    account = _get_org_account(db, org_id=current_user.org_id, account_id=account_id)
    if payload.cost_explorer_enabled:
        require_feature(db, current_user.org_id, Feature.COST_EXPLORER_RECONCILIATION)
    row = service.get_or_create_settings(db, org_id=account.org_id, account_id=account.id)
    db.commit()
    db.refresh(row)
    invalidate_org_cache(account.org_id)
    return AttributionSettingsResponse.model_validate(row)


@router.put("/attribution/settings", response_model=AttributionSettingsResponse)
def update_attribution_settings(
    account_id: uuid.UUID,
    payload: UpdateAttributionSettingsRequest,
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
    service: CostAttributionService = Depends(get_attribution_service),
) -> AttributionSettingsResponse:
    account = _get_org_account(db, org_id=current_user.org_id, account_id=account_id)
    if payload.cost_explorer_enabled:
        require_feature(db, current_user.org_id, Feature.COST_EXPLORER_RECONCILIATION)
    row = service.get_or_create_settings(db, org_id=account.org_id, account_id=account.id)
    row.tag_keys = [k.strip() for k in payload.tag_keys if k.strip()]
    row.cloudtrail_enabled = payload.cloudtrail_enabled
    row.athena_enabled = payload.athena_enabled
    row.cost_explorer_enabled = payload.cost_explorer_enabled
    row.retention_days = payload.retention_days

    record_audit_event(
        db,
        org_id=account.org_id,
        actor_user_id=current_user.id,
        action="attribution.settings_updated",
        target_type="aws_account",
        target_id=str(account.id),
        details={
            "tag_keys": row.tag_keys,
            "cloudtrail_enabled": row.cloudtrail_enabled,
            "athena_enabled": row.athena_enabled,
            "cost_explorer_enabled": row.cost_explorer_enabled,
            "retention_days": row.retention_days,
        },
    )
    db.commit()
    db.refresh(row)
    invalidate_org_cache(account.org_id)
    return AttributionSettingsResponse.model_validate(row)


@router.get("/owner-mappings", response_model=list[OwnerMappingResponse])
def list_owner_mappings(
    account_id: uuid.UUID,
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN, UserRole.VIEWER)),
    db: Session = Depends(get_db),
) -> list[OwnerMappingResponse]:
    _get_org_account(db, org_id=current_user.org_id, account_id=account_id)
    rows = list(
        db.scalars(
            select(OwnerMapping)
            .where(OwnerMapping.account_id == account_id)
            .order_by(OwnerMapping.display_name.asc())
        )
    )
    return [OwnerMappingResponse.model_validate(r) for r in rows]


@router.post(
    "/owner-mappings",
    response_model=OwnerMappingResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_owner_mapping(
    account_id: uuid.UUID,
    payload: CreateOwnerMappingRequest,
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> OwnerMappingResponse:
    account = _get_org_account(db, org_id=current_user.org_id, account_id=account_id)
    raw = payload.raw_identity.strip()
    existing = db.scalar(
        select(OwnerMapping).where(
            OwnerMapping.account_id == account_id,
            OwnerMapping.raw_identity == raw,
        )
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Mapping already exists for '{raw}'",
        )
    row = OwnerMapping(
        org_id=account.org_id,
        account_id=account.id,
        raw_identity=raw,
        display_name=payload.display_name.strip(),
        team=payload.team.strip() if payload.team else None,
    )
    db.add(row)
    db.flush()
    record_audit_event(
        db,
        org_id=account.org_id,
        actor_user_id=current_user.id,
        action="owner_mapping.created",
        target_type="owner_mapping",
        target_id=str(row.id),
        details={
            "raw_identity": row.raw_identity,
            "display_name": row.display_name,
            "team": row.team,
        },
    )
    db.commit()
    db.refresh(row)
    invalidate_org_cache(account.org_id)
    return OwnerMappingResponse.model_validate(row)


@router.put("/owner-mappings/{mapping_id}", response_model=OwnerMappingResponse)
def update_owner_mapping(
    account_id: uuid.UUID,
    mapping_id: uuid.UUID,
    payload: UpdateOwnerMappingRequest,
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> OwnerMappingResponse:
    _get_org_account(db, org_id=current_user.org_id, account_id=account_id)
    row = db.scalar(
        select(OwnerMapping).where(
            OwnerMapping.id == mapping_id,
            OwnerMapping.account_id == account_id,
        )
    )
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Owner mapping not found")
    row.display_name = payload.display_name.strip()
    row.team = payload.team.strip() if payload.team else None
    record_audit_event(
        db,
        org_id=row.org_id,
        actor_user_id=current_user.id,
        action="owner_mapping.updated",
        target_type="owner_mapping",
        target_id=str(row.id),
        details={
            "raw_identity": row.raw_identity,
            "display_name": row.display_name,
            "team": row.team,
        },
    )
    db.commit()
    db.refresh(row)
    invalidate_org_cache(row.org_id)
    return OwnerMappingResponse.model_validate(row)


@router.delete("/owner-mappings/{mapping_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_owner_mapping(
    account_id: uuid.UUID,
    mapping_id: uuid.UUID,
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> None:
    _get_org_account(db, org_id=current_user.org_id, account_id=account_id)
    row = db.scalar(
        select(OwnerMapping).where(
            OwnerMapping.id == mapping_id,
            OwnerMapping.account_id == account_id,
        )
    )
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Owner mapping not found")
    record_audit_event(
        db,
        org_id=row.org_id,
        actor_user_id=current_user.id,
        action="owner_mapping.deleted",
        target_type="owner_mapping",
        target_id=str(row.id),
        details={"raw_identity": row.raw_identity},
    )
    db.delete(row)
    db.commit()
    invalidate_org_cache(row.org_id)
