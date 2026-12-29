import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_remediation_runner, get_sqs_service, require_roles
from app.core.config import get_settings
from app.db.session import get_db
from app.models.aws_account import AWSAccount
from app.models.finding import Finding
from app.models.remediation_job import RemediationJob, RemediationStatus
from app.models.user import User, UserRole
from app.policy.engine import SUPPORTED_REMEDIATION_ACTIONS
from app.schemas.remediations import (
    ApproveRejectRequest,
    DryRunRequest,
    DryRunResponse,
    EvaluateAccountRequest,
    RemediationJobResponse,
)
from app.services.audit import record_audit_event
from app.services.cache import api_cache, hash_cache_key, invalidate_org_cache
from app.services.entitlements import Feature, require_feature
from app.services.iac_detection import format_iac_block_reason, resolve_finding_iac
from app.services.remediation_runner import RemediationRunnerService
from app.services.sqs_queue import SqsQueueService

router = APIRouter(prefix="/remediations", tags=["remediations"])


def _require_remediation_role(account: AWSAccount | None) -> AWSAccount:
    if not account:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="AWS account not found")
    if not account.remediation_role_arn_encrypted:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Account '{account.name}' is connected in read-only scan mode without a "
                "CostGuardRemediationRole ARN. Open AWS Accounts -> Enable Remediation to attach "
                "the role before running write actions."
            ),
        )
    return account


@router.post("/dry-run", response_model=DryRunResponse)
def dry_run_remediation(
    payload: DryRunRequest,
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
    runner: RemediationRunnerService = Depends(get_remediation_runner),
) -> DryRunResponse:
    finding = db.scalar(
        select(Finding).where(
            Finding.id == payload.finding_id,
            Finding.org_id == current_user.org_id,
        )
    )
    if not finding:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Finding not found")
    if finding.recommended_action not in SUPPORTED_REMEDIATION_ACTIONS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Action '{finding.recommended_action}' does not support automated remediation",
        )
    account = db.get(AWSAccount, finding.aws_account_id)
    if not account:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="AWS account not found")

    result = runner.dry_run_finding(db, finding=finding, account=account)
    return DryRunResponse(**result)


@router.post("/evaluate", response_model=list[dict[str, Any]])
def evaluate_account_policies(
    payload: EvaluateAccountRequest,
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
    runner: RemediationRunnerService = Depends(get_remediation_runner),
) -> list[dict[str, Any]]:
    require_feature(db, current_user.org_id, Feature.APPROVAL_QUEUE)
    account = db.scalar(
        select(AWSAccount).where(
            AWSAccount.id == payload.aws_account_id,
            AWSAccount.org_id == current_user.org_id,
        )
    )
    if not account:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="AWS account not found")

    use_async = (
        payload.async_dispatch
        if payload.async_dispatch is not None
        else get_settings().REMEDIATION_ASYNC_ENABLED
    )
    result = runner.evaluate_account_findings(
        db,
        account=account,
        actor_user_id=current_user.id,
        execute_auto=payload.execute_auto,
        async_dispatch=use_async,
    )
    invalidate_org_cache(current_user.org_id)
    return result


@router.post(
    "/findings/{finding_id}/request", response_model=RemediationJobResponse, status_code=201
)
def request_remediation(
    finding_id: uuid.UUID,
    x_idempotency_key: str | None = Header(default=None),
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> RemediationJob | RemediationJobResponse:
    if x_idempotency_key:
        idem_key = f"idem:{current_user.org_id}:req_rem:{x_idempotency_key}"
        prev = api_cache.get(idem_key)
        if prev is not None:
            return prev
    require_feature(db, current_user.org_id, Feature.APPROVAL_QUEUE)
    finding = db.scalar(
        select(Finding).where(Finding.id == finding_id, Finding.org_id == current_user.org_id)
    )
    if not finding:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Finding not found")
    if finding.recommended_action not in SUPPORTED_REMEDIATION_ACTIONS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Action '{finding.recommended_action}' is advisory-only",
        )
    iac_info = resolve_finding_iac(finding.tags, finding.evidence)
    if iac_info and iac_info.get("managed"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=format_iac_block_reason(iac_info),
        )
    _require_remediation_role(db.get(AWSAccount, finding.aws_account_id))

    existing = db.scalar(
        select(RemediationJob).where(
            RemediationJob.finding_id == finding.id,
            RemediationJob.status.in_(
                [
                    RemediationStatus.PENDING_APPROVAL,
                    RemediationStatus.APPROVED,
                    RemediationStatus.QUEUED,
                    RemediationStatus.RUNNING,
                ]
            ),
        )
    )
    if existing:
        return existing

    job = RemediationJob(
        org_id=current_user.org_id,
        aws_account_id=finding.aws_account_id,
        finding_id=finding.id,
        action_type=finding.recommended_action,
        idempotency_key=f"manual:{finding.id}:{uuid.uuid4()}",
        status=RemediationStatus.PENDING_APPROVAL,
        requested_by_user_id=current_user.id,
        decision_reason="Manual remediation requested",
    )
    db.add(job)
    db.flush()
    record_audit_event(
        db,
        org_id=current_user.org_id,
        actor_user_id=current_user.id,
        action="remediation.requested",
        target_type="remediation_job",
        target_id=str(job.id),
        details={"finding_id": str(finding.id), "action_type": job.action_type},
    )
    db.commit()
    db.refresh(job)
    invalidate_org_cache(current_user.org_id)
    resp = RemediationJobResponse.model_validate(job)
    if x_idempotency_key:
        api_cache.set(
            f"idem:{current_user.org_id}:req_rem:{x_idempotency_key}", resp, ttl_seconds=120.0
        )
    return resp


@router.post("/{job_id}/approve", response_model=RemediationJobResponse)
def approve_remediation(
    job_id: uuid.UUID,
    payload: ApproveRejectRequest | None = None,
    x_idempotency_key: str | None = Header(default=None),
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
    runner: RemediationRunnerService = Depends(get_remediation_runner),
    sqs: SqsQueueService = Depends(get_sqs_service),
) -> RemediationJob | RemediationJobResponse:
    if x_idempotency_key:
        idem_key = f"idem:{current_user.org_id}:approve:{job_id}:{x_idempotency_key}"
        prev = api_cache.get(idem_key)
        if prev is not None:
            return prev
    require_feature(db, current_user.org_id, Feature.APPROVAL_QUEUE)
    job = db.scalar(
        select(RemediationJob).where(
            RemediationJob.id == job_id,
            RemediationJob.org_id == current_user.org_id,
        )
    )
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Remediation job not found"
        )
    if job.status in {RemediationStatus.SUCCEEDED, RemediationStatus.ROLLED_BACK}:
        return job
    if job.status == RemediationStatus.REJECTED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Rejected remediation job cannot be approved",
        )
    finding = db.get(Finding, job.finding_id)
    if finding:
        iac_info = resolve_finding_iac(finding.tags, finding.evidence)
        if iac_info and iac_info.get("managed"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=format_iac_block_reason(iac_info),
            )
    _require_remediation_role(db.get(AWSAccount, job.aws_account_id))

    job.approved_by_user_id = current_user.id
    job.approved_at = datetime.now(UTC)
    if payload and payload.reason:
        job.decision_reason = payload.reason

    use_async = (
        payload.async_mode
        if (payload and payload.async_mode is not None)
        else get_settings().REMEDIATION_ASYNC_ENABLED
    )
    record_audit_event(
        db,
        org_id=current_user.org_id,
        actor_user_id=current_user.id,
        action="remediation.approved",
        target_type="remediation_job",
        target_id=str(job.id),
        details={"async": use_async, "reason": job.decision_reason},
    )

    if use_async:
        job.status = RemediationStatus.QUEUED
        db.commit()
        sqs.publish_remediation_job(
            remediation_job_id=job.id,
            org_id=job.org_id,
            aws_account_id=job.aws_account_id,
        )
        db.refresh(job)
        invalidate_org_cache(current_user.org_id)
        resp = RemediationJobResponse.model_validate(job)
        if x_idempotency_key:
            api_cache.set(
                f"idem:{current_user.org_id}:approve:{job_id}:{x_idempotency_key}",
                resp,
                ttl_seconds=120.0,
            )
        return resp

    job.status = RemediationStatus.APPROVED
    db.commit()
    executed = runner.execute_job(db, job=job, actor_user_id=current_user.id)
    invalidate_org_cache(current_user.org_id)
    resp = RemediationJobResponse.model_validate(executed)
    if x_idempotency_key:
        api_cache.set(
            f"idem:{current_user.org_id}:approve:{job_id}:{x_idempotency_key}",
            resp,
            ttl_seconds=120.0,
        )
    return resp


@router.post("/{job_id}/reject", response_model=RemediationJobResponse)
def reject_remediation(
    job_id: uuid.UUID,
    payload: ApproveRejectRequest | None = None,
    x_idempotency_key: str | None = Header(default=None),
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> RemediationJob | RemediationJobResponse:
    if x_idempotency_key:
        idem_key = f"idem:{current_user.org_id}:reject:{job_id}:{x_idempotency_key}"
        prev = api_cache.get(idem_key)
        if prev is not None:
            return prev
    require_feature(db, current_user.org_id, Feature.APPROVAL_QUEUE)
    job = db.scalar(
        select(RemediationJob).where(
            RemediationJob.id == job_id,
            RemediationJob.org_id == current_user.org_id,
        )
    )
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Remediation job not found"
        )
    if job.status != RemediationStatus.PENDING_APPROVAL:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot reject job in status '{job.status.value}'",
        )

    job.status = RemediationStatus.REJECTED
    job.approved_by_user_id = current_user.id
    job.approved_at = datetime.now(UTC)
    if payload and payload.reason:
        job.decision_reason = payload.reason

    record_audit_event(
        db,
        org_id=current_user.org_id,
        actor_user_id=current_user.id,
        action="remediation.rejected",
        target_type="remediation_job",
        target_id=str(job.id),
        details={"reason": job.decision_reason},
    )
    db.commit()
    db.refresh(job)
    invalidate_org_cache(current_user.org_id)
    resp = RemediationJobResponse.model_validate(job)
    if x_idempotency_key:
        api_cache.set(
            f"idem:{current_user.org_id}:reject:{job_id}:{x_idempotency_key}",
            resp,
            ttl_seconds=120.0,
        )
    return resp


@router.post("/{job_id}/rollback", response_model=RemediationJobResponse)
def rollback_remediation(
    job_id: uuid.UUID,
    x_idempotency_key: str | None = Header(default=None),
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
    runner: RemediationRunnerService = Depends(get_remediation_runner),
) -> RemediationJob | RemediationJobResponse:
    if x_idempotency_key:
        idem_key = f"idem:{current_user.org_id}:rollback:{job_id}:{x_idempotency_key}"
        prev = api_cache.get(idem_key)
        if prev is not None:
            return prev
    job = db.scalar(
        select(RemediationJob).where(
            RemediationJob.id == job_id,
            RemediationJob.org_id == current_user.org_id,
        )
    )
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Remediation job not found"
        )
    try:
        rolled = runner.rollback_job(db, job=job, actor_user_id=current_user.id)
        invalidate_org_cache(current_user.org_id)
        resp = RemediationJobResponse.model_validate(rolled)
        if x_idempotency_key:
            api_cache.set(
                f"idem:{current_user.org_id}:rollback:{job_id}:{x_idempotency_key}",
                resp,
                ttl_seconds=120.0,
            )
        return resp
    except NotImplementedError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc


@router.get("", response_model=list[RemediationJobResponse])
def list_remediations(
    aws_account_id: uuid.UUID | None = Query(default=None),
    job_status: RemediationStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN, UserRole.VIEWER)),
    db: Session = Depends(get_db),
) -> list[RemediationJobResponse]:
    cache_key = (
        f"org:{current_user.org_id}:remediations:"
        f"{hash_cache_key(aws_account_id, job_status, limit, offset)}"
    )
    cached = api_cache.get(cache_key)
    if cached is not None:
        return cached
    stmt = select(RemediationJob).where(RemediationJob.org_id == current_user.org_id)
    if aws_account_id is not None:
        stmt = stmt.where(RemediationJob.aws_account_id == aws_account_id)
    if job_status is not None:
        stmt = stmt.where(RemediationJob.status == job_status)
    rows = [
        RemediationJobResponse.model_validate(r)
        for r in db.scalars(
            stmt.order_by(RemediationJob.created_at.desc()).limit(limit).offset(offset)
        )
    ]
    api_cache.set(cache_key, rows, ttl_seconds=15.0)
    return rows


@router.get("/{job_id}", response_model=RemediationJobResponse)
def get_remediation(
    job_id: uuid.UUID,
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN, UserRole.VIEWER)),
    db: Session = Depends(get_db),
) -> RemediationJob:
    job = db.scalar(
        select(RemediationJob).where(
            RemediationJob.id == job_id,
            RemediationJob.org_id == current_user.org_id,
        )
    )
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Remediation job not found"
        )
    return job
