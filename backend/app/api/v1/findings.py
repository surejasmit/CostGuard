import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.session import get_db
from app.models.finding import Finding, FindingStatus, RiskLevel
from app.models.user import User, UserRole
from app.schemas.findings import (
    BulkUpdateFindingStatusRequest,
    BulkUpdateFindingStatusResponse,
    FindingListResponse,
    FindingResponse,
    FindingsSummaryResponse,
    FindingSummaryBucket,
    UpdateFindingStatusRequest,
)
from app.services.audit import record_audit_event
from app.services.cache import api_cache, hash_cache_key, invalidate_org_cache

router = APIRouter(prefix="/findings", tags=["findings"])


def _apply_finding_filters(
    stmt,
    *,
    org_id: uuid.UUID,
    aws_account_id: uuid.UUID | None,
    region: str | None,
    resource_type: str | None,
    risk_level: RiskLevel | None,
    finding_status: FindingStatus | None,
    min_savings: Decimal | None,
):
    stmt = stmt.where(Finding.org_id == org_id)
    if aws_account_id is not None:
        stmt = stmt.where(Finding.aws_account_id == aws_account_id)
    if region:
        stmt = stmt.where(Finding.region == region)
    if resource_type:
        stmt = stmt.where(Finding.resource_type == resource_type)
    if risk_level is not None:
        stmt = stmt.where(Finding.risk_level == risk_level)
    if finding_status is not None:
        stmt = stmt.where(Finding.status == finding_status)
    if min_savings is not None:
        stmt = stmt.where(Finding.estimated_monthly_savings_usd >= min_savings)
    return stmt


@router.get("/summary", response_model=FindingsSummaryResponse)
def get_findings_summary(
    aws_account_id: uuid.UUID | None = Query(default=None),
    finding_status: FindingStatus = Query(default=FindingStatus.OPEN, alias="status"),
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN, UserRole.VIEWER)),
    db: Session = Depends(get_db),
) -> FindingsSummaryResponse:
    cache_key = (
        f"org:{current_user.org_id}:findings_summary:{aws_account_id}:{finding_status.value}"
    )
    cached = api_cache.get(cache_key)
    if cached is not None:
        return cached

    base_filters = [
        Finding.org_id == current_user.org_id,
        Finding.status == finding_status,
    ]
    if aws_account_id is not None:
        base_filters.append(Finding.aws_account_id == aws_account_id)

    grouped_rows = db.execute(
        select(
            Finding.resource_type,
            Finding.region,
            Finding.risk_level,
            func.count(Finding.id),
            func.coalesce(func.sum(Finding.estimated_monthly_savings_usd), Decimal("0.00")),
        )
        .where(*base_filters)
        .group_by(Finding.resource_type, Finding.region, Finding.risk_level)
    ).all()

    total_count = 0
    total_waste = Decimal("0.00")
    by_type_acc: dict[str, tuple[int, Decimal]] = {}
    by_region_acc: dict[str, tuple[int, Decimal]] = {}
    by_risk_acc: dict[str, tuple[int, Decimal]] = {}
    for rtype, region, risk, cnt, savings in grouped_rows:
        c_int = int(cnt)
        s_dec = Decimal(str(savings))
        total_count += c_int
        total_waste += s_dec
        for acc, key in (
            (by_type_acc, str(rtype)),
            (by_region_acc, str(region)),
            (by_risk_acc, risk.value if hasattr(risk, "value") else str(risk)),
        ):
            pc, ps = acc.get(key, (0, Decimal("0.00")))
            acc[key] = (pc + c_int, ps + s_dec)

    def _to_buckets(acc: dict[str, tuple[int, Decimal]]) -> list[FindingSummaryBucket]:
        return [
            FindingSummaryBucket(key=k, count=cnt, monthly_savings_usd=sav)
            for k, (cnt, sav) in sorted(acc.items(), key=lambda x: x[1][1], reverse=True)
        ]

    result = FindingsSummaryResponse(
        total_open_findings=total_count,
        total_monthly_waste_usd=total_waste,
        by_resource_type=_to_buckets(by_type_acc),
        by_region=_to_buckets(by_region_acc),
        by_risk_level=_to_buckets(by_risk_acc),
    )
    api_cache.set(cache_key, result, ttl_seconds=20.0)
    return result


@router.get("", response_model=FindingListResponse)
def list_findings(
    aws_account_id: uuid.UUID | None = Query(default=None),
    region: str | None = Query(default=None),
    resource_type: str | None = Query(default=None),
    risk_level: RiskLevel | None = Query(default=None),
    finding_status: FindingStatus | None = Query(default=None, alias="status"),
    min_savings: Decimal | None = Query(default=None, ge=0),
    sort_by: str = Query(default="savings_desc", pattern="^(savings_desc|savings_asc|last_seen)$"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN, UserRole.VIEWER)),
    db: Session = Depends(get_db),
) -> FindingListResponse:
    key_hash = hash_cache_key(
        aws_account_id,
        region,
        resource_type,
        risk_level,
        finding_status,
        min_savings,
        sort_by,
        limit,
        offset,
    )
    cache_key = f"org:{current_user.org_id}:findings:{key_hash}"
    cached = api_cache.get(cache_key)
    if cached is not None:
        return cached

    query_stmt = _apply_finding_filters(
        select(
            Finding,
            func.count(Finding.id).over().label("_total_count"),
            func.coalesce(
                func.sum(Finding.estimated_monthly_savings_usd).over(), Decimal("0.00")
            ).label("_total_savings"),
        ),
        org_id=current_user.org_id,
        aws_account_id=aws_account_id,
        region=region,
        resource_type=resource_type,
        risk_level=risk_level,
        finding_status=finding_status,
        min_savings=min_savings,
    )
    if sort_by == "savings_asc":
        query_stmt = query_stmt.order_by(Finding.estimated_monthly_savings_usd.asc())
    elif sort_by == "last_seen":
        query_stmt = query_stmt.order_by(Finding.last_seen_at.desc())
    else:
        query_stmt = query_stmt.order_by(Finding.estimated_monthly_savings_usd.desc())

    rows = db.execute(query_stmt.limit(limit).offset(offset)).all()
    if rows:
        total_count = int(rows[0][1])
        total_savings = Decimal(str(rows[0][2]))
        items = [FindingResponse.model_validate(r[0]) for r in rows]
    else:
        agg_stmt = _apply_finding_filters(
            select(
                func.count(Finding.id),
                func.coalesce(func.sum(Finding.estimated_monthly_savings_usd), Decimal("0.00")),
            ),
            org_id=current_user.org_id,
            aws_account_id=aws_account_id,
            region=region,
            resource_type=resource_type,
            risk_level=risk_level,
            finding_status=finding_status,
            min_savings=min_savings,
        )
        cnt_val, sav_val = db.execute(agg_stmt).one()
        total_count = int(cnt_val)
        total_savings = Decimal(str(sav_val))
        items = []

    result = FindingListResponse(
        total=total_count,
        limit=limit,
        offset=offset,
        total_monthly_savings_usd=total_savings,
        items=items,
    )
    api_cache.set(cache_key, result, ttl_seconds=20.0)
    return result


@router.patch("/bulk-status", response_model=BulkUpdateFindingStatusResponse)
def bulk_update_finding_status(
    payload: BulkUpdateFindingStatusRequest,
    x_idempotency_key: str | None = Header(default=None),
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> BulkUpdateFindingStatusResponse:
    if payload.status not in {FindingStatus.OPEN, FindingStatus.IGNORED}:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Only 'open' or 'ignored' status can be set manually via this endpoint",
        )
    if x_idempotency_key:
        idem_key = f"idem:{current_user.org_id}:bulk_status:{x_idempotency_key}"
        prev = api_cache.get(idem_key)
        if prev is not None:
            return prev

    findings = list(
        db.scalars(
            select(Finding).where(
                Finding.id.in_(payload.finding_ids),
                Finding.org_id == current_user.org_id,
            )
        )
    )
    for finding in findings:
        finding.status = payload.status
    if findings:
        record_audit_event(
            db,
            org_id=current_user.org_id,
            actor_user_id=current_user.id,
            action="finding.bulk_status_updated",
            target_type="finding",
            target_id=",".join(str(f.id) for f in findings[:10]),
            details={"count": len(findings), "to": payload.status.value},
        )
    db.commit()
    invalidate_org_cache(current_user.org_id)
    resp = BulkUpdateFindingStatusResponse(updated_count=len(findings), status=payload.status)
    if x_idempotency_key:
        api_cache.set(idem_key, resp, ttl_seconds=120.0)
    return resp


@router.get("/{finding_id}", response_model=FindingResponse)
def get_finding(
    finding_id: uuid.UUID,
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN, UserRole.VIEWER)),
    db: Session = Depends(get_db),
) -> Finding:
    finding = db.scalar(
        select(Finding).where(Finding.id == finding_id, Finding.org_id == current_user.org_id)
    )
    if not finding:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Finding not found")
    return finding


@router.patch("/{finding_id}/status", response_model=FindingResponse)
def update_finding_status(
    finding_id: uuid.UUID,
    payload: UpdateFindingStatusRequest,
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> Finding:
    if payload.status not in {FindingStatus.OPEN, FindingStatus.IGNORED}:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Only 'open' or 'ignored' status can be set manually via this endpoint",
        )

    finding = db.scalar(
        select(Finding).where(Finding.id == finding_id, Finding.org_id == current_user.org_id)
    )
    if not finding:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Finding not found")

    prev = finding.status.value
    finding.status = payload.status
    record_audit_event(
        db,
        org_id=current_user.org_id,
        actor_user_id=current_user.id,
        action="finding.status_updated",
        target_type="finding",
        target_id=str(finding.id),
        details={"from": prev, "to": payload.status.value, "resource_id": finding.resource_id},
    )
    db.commit()
    db.refresh(finding)
    invalidate_org_cache(current_user.org_id)
    return finding
