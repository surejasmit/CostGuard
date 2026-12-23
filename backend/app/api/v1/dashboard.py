import hashlib
import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.session import get_db
from app.models.aws_account import AccountStatus, AWSAccount
from app.models.finding import Finding, FindingStatus
from app.models.remediation_job import RemediationJob, RemediationStatus
from app.models.scan_job import ScanJob, ScanStatus
from app.models.user import User, UserRole
from app.schemas.dashboard import (
    AccountBreakdownBucket,
    DashboardOverviewResponse,
    ScanTrendPoint,
)
from app.schemas.findings import FindingSummaryBucket
from app.services.cache import api_cache

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


def _to_buckets(acc: dict[str, tuple[int, Decimal]]) -> list[FindingSummaryBucket]:
    sorted_items = sorted(acc.items(), key=lambda x: x[1][1], reverse=True)
    return [
        FindingSummaryBucket(key=k, count=cnt, monthly_savings_usd=savings)
        for k, (cnt, savings) in sorted_items
    ]


@router.get("/overview", response_model=DashboardOverviewResponse)
def get_dashboard_overview(
    response: Response,
    aws_account_id: uuid.UUID | None = Query(default=None),
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN, UserRole.VIEWER)),
    db: Session = Depends(get_db),
) -> DashboardOverviewResponse:
    org_id = current_user.org_id
    cache_key = f"org:{org_id}:overview:{aws_account_id or 'all'}"
    cached = api_cache.get(cache_key)
    if cached is not None:
        etag = hashlib.sha256(cached.model_dump_json().encode("utf-8")).hexdigest()[:16]
        response.headers["ETag"] = f'"{etag}"'
        response.headers["Cache-Control"] = "private, max-age=10"
        return cached

    # Single aggregate query replaces 7 separate count/sum/group-by round-trips
    finding_filters = [
        Finding.org_id == org_id,
        Finding.status.in_([FindingStatus.OPEN, FindingStatus.REMEDIATED]),
    ]
    if aws_account_id is not None:
        finding_filters.append(Finding.aws_account_id == aws_account_id)

    finding_rows = db.execute(
        select(
            Finding.status,
            Finding.resource_type,
            Finding.region,
            Finding.risk_level,
            func.count(Finding.id),
            func.coalesce(func.sum(Finding.estimated_monthly_savings_usd), Decimal("0.00")),
        )
        .where(*finding_filters)
        .group_by(Finding.status, Finding.resource_type, Finding.region, Finding.risk_level)
    ).all()

    open_count = 0
    open_waste = Decimal("0.00")
    realized_waste = Decimal("0.00")
    by_type_acc: dict[str, tuple[int, Decimal]] = {}
    by_region_acc: dict[str, tuple[int, Decimal]] = {}
    by_risk_acc: dict[str, tuple[int, Decimal]] = {}

    for st, rtype, region, risk, cnt, savings in finding_rows:
        cnt_int = int(cnt)
        sav_dec = Decimal(str(savings))
        if st == FindingStatus.REMEDIATED:
            realized_waste += sav_dec
            continue
        open_count += cnt_int
        open_waste += sav_dec
        for acc, key in (
            (by_type_acc, str(rtype)),
            (by_region_acc, str(region)),
            (by_risk_acc, risk.value if hasattr(risk, "value") else str(risk)),
        ):
            prev_c, prev_s = acc.get(key, (0, Decimal("0.00")))
            acc[key] = (prev_c + cnt_int, prev_s + sav_dec)

    rem_filters = [
        RemediationJob.org_id == org_id,
        RemediationJob.status == RemediationStatus.PENDING_APPROVAL,
    ]
    if aws_account_id is not None:
        rem_filters.append(RemediationJob.aws_account_id == aws_account_id)
    pending_approvals = db.scalar(select(func.count(RemediationJob.id)).where(*rem_filters))

    acct_count_filters = [
        AWSAccount.org_id == org_id,
        AWSAccount.status == AccountStatus.CONNECTED,
    ]
    if aws_account_id is not None:
        acct_count_filters.append(AWSAccount.id == aws_account_id)
    connected_accounts = db.scalar(select(func.count(AWSAccount.id)).where(*acct_count_filters))

    acct_filters = [Finding.org_id == org_id, Finding.status == FindingStatus.OPEN]
    if aws_account_id is not None:
        acct_filters.append(Finding.aws_account_id == aws_account_id)
    acct_rows = db.execute(
        select(
            AWSAccount.id,
            AWSAccount.name,
            AWSAccount.aws_account_id,
            func.count(Finding.id),
            func.coalesce(func.sum(Finding.estimated_monthly_savings_usd), Decimal("0.00")),
        )
        .join(Finding, Finding.aws_account_id == AWSAccount.id)
        .where(*acct_filters)
        .group_by(AWSAccount.id, AWSAccount.name, AWSAccount.aws_account_id)
        .order_by(func.sum(Finding.estimated_monthly_savings_usd).desc())
    ).all()

    by_account = [
        AccountBreakdownBucket(
            account_id=str(r[0]),
            account_name=r[1],
            aws_account_id=r[2],
            count=int(r[3]),
            monthly_savings_usd=Decimal(str(r[4])),
        )
        for r in acct_rows
    ]

    scan_filters = [
        ScanJob.org_id == org_id,
        ScanJob.status.in_([ScanStatus.COMPLETED, ScanStatus.PARTIAL]),
    ]
    if aws_account_id is not None:
        scan_filters.append(ScanJob.aws_account_id == aws_account_id)
    recent_scans = list(
        db.scalars(
            select(ScanJob).where(*scan_filters).order_by(ScanJob.created_at.desc()).limit(15)
        )
    )
    trends = [
        ScanTrendPoint(
            scan_id=str(s.id),
            date=(s.completed_at or s.created_at).strftime("%Y-%m-%d %H:%M"),
            monthly_savings_usd=s.total_monthly_savings_usd,
            findings_count=s.findings_count,
        )
        for s in reversed(recent_scans)
    ]

    result = DashboardOverviewResponse(
        total_monthly_waste_usd=open_waste,
        savings_realized_usd=realized_waste,
        open_findings_count=open_count,
        pending_approvals_count=int(pending_approvals or 0),
        connected_accounts_count=int(connected_accounts or 0),
        trends=trends,
        by_resource_type=_to_buckets(by_type_acc),
        by_region=_to_buckets(by_region_acc),
        by_risk_level=_to_buckets(by_risk_acc),
        by_account=by_account,
    )
    api_cache.set(cache_key, result, ttl_seconds=20.0)
    etag = hashlib.sha256(result.model_dump_json().encode("utf-8")).hexdigest()[:16]
    response.headers["ETag"] = f'"{etag}"'
    response.headers["Cache-Control"] = "private, max-age=10"
    return result
