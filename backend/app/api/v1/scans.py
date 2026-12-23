import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_scan_runner, get_sqs_service, require_roles
from app.core.config import get_settings
from app.core.middleware import limiter
from app.db.session import get_db
from app.models.aws_account import AccountStatus, AWSAccount
from app.models.scan_job import ScanJob, ScanStatus, ScanTrigger
from app.models.user import User, UserRole
from app.schemas.scans import ScanJobResponse, TriggerScanRequest
from app.services.audit import record_audit_event
from app.services.cache import api_cache, hash_cache_key, invalidate_org_cache
from app.services.scan_runner import ScanRunnerService
from app.services.sqs_queue import SqsQueueService

router = APIRouter(prefix="/scans", tags=["scans"])


@router.post("", response_model=ScanJobResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("20/minute")
def trigger_scan(
    request: Request,
    payload: TriggerScanRequest,
    async_mode: bool | None = Query(default=None),
    x_idempotency_key: str | None = Header(default=None),
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
    runner: ScanRunnerService = Depends(get_scan_runner),
    sqs: SqsQueueService = Depends(get_sqs_service),
) -> ScanJob | ScanJobResponse:
    if x_idempotency_key:
        idem_key = f"idem:{current_user.org_id}:trigger_scan:{x_idempotency_key}"
        cached = api_cache.get(idem_key)
        if cached is not None:
            return cached

    account = db.scalar(
        select(AWSAccount).where(
            AWSAccount.id == payload.aws_account_id,
            AWSAccount.org_id == current_user.org_id,
        )
    )
    if not account:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="AWS account not found")
    if account.status == AccountStatus.PENDING or not account.role_arn_encrypted:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="AWS account must be connected before running a scan",
        )

    use_async = async_mode if async_mode is not None else get_settings().SCAN_ASYNC_ENABLED
    if use_async:
        job = ScanJob(
            org_id=account.org_id,
            aws_account_id=account.id,
            triggered_by_user_id=current_user.id,
            trigger=ScanTrigger.MANUAL,
            status=ScanStatus.PENDING,
        )
        db.add(job)
        db.flush()
        record_audit_event(
            db,
            org_id=account.org_id,
            actor_user_id=current_user.id,
            action="scan.queued",
            target_type="scan_job",
            target_id=str(job.id),
            details={"aws_account_id": str(account.id), "regions": payload.regions},
        )
        db.commit()
        db.refresh(job)
        invalidate_org_cache(current_user.org_id)
        sqs.publish_scan_job(
            scan_job_id=job.id,
            org_id=account.org_id,
            aws_account_id=account.id,
            regions=payload.regions,
        )
        resp = ScanJobResponse.model_validate(job)
        if x_idempotency_key:
            api_cache.set(idem_key, resp, ttl_seconds=120.0)
        return resp

    job = runner.run_scan(
        db,
        account=account,
        actor_user_id=current_user.id,
        trigger=ScanTrigger.MANUAL,
        regions=payload.regions,
    )
    invalidate_org_cache(current_user.org_id)
    resp = ScanJobResponse.model_validate(job)
    if x_idempotency_key:
        api_cache.set(idem_key, resp, ttl_seconds=120.0)
    return resp


@router.get("", response_model=list[ScanJobResponse])
def list_scans(
    aws_account_id: uuid.UUID | None = Query(default=None),
    scan_status: ScanStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN, UserRole.VIEWER)),
    db: Session = Depends(get_db),
) -> list[ScanJobResponse]:
    cache_key = (
        f"org:{current_user.org_id}:scans:"
        f"{hash_cache_key(aws_account_id, scan_status, limit, offset)}"
    )
    cached = api_cache.get(cache_key)
    if cached is not None:
        return cached

    stmt = select(ScanJob).where(ScanJob.org_id == current_user.org_id)
    if aws_account_id is not None:
        stmt = stmt.where(ScanJob.aws_account_id == aws_account_id)
    if scan_status is not None:
        stmt = stmt.where(ScanJob.status == scan_status)
    stmt = stmt.order_by(ScanJob.created_at.desc()).limit(limit).offset(offset)
    rows = [ScanJobResponse.model_validate(s) for s in db.scalars(stmt)]
    # Shorter TTL when any scan is pending/running so live polling observes transitions promptly
    has_active = any(s.status in {ScanStatus.PENDING, ScanStatus.RUNNING} for s in rows)
    api_cache.set(cache_key, rows, ttl_seconds=1.5 if has_active else 15.0)
    return rows


@router.get("/{scan_id}", response_model=ScanJobResponse)
def get_scan(
    scan_id: uuid.UUID,
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN, UserRole.VIEWER)),
    db: Session = Depends(get_db),
) -> ScanJob:
    job = db.scalar(
        select(ScanJob).where(ScanJob.id == scan_id, ScanJob.org_id == current_user.org_id)
    )
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Scan job not found")
    return job
