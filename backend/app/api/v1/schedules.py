import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_scheduler_service, get_sqs_service, require_roles
from app.db.session import get_db
from app.models.aws_account import AccountStatus, AWSAccount
from app.models.scan_schedule import ScanSchedule, ScheduleCadence
from app.models.user import User, UserRole
from app.schemas.schedules import (
    ScheduleResponse,
    UpdateScheduleRequest,
    UpsertScheduleRequest,
)
from app.services.audit import record_audit_event
from app.services.entitlements import Feature, require_feature
from app.services.scheduler import (
    SchedulerService,
    build_eventbridge_cron,
    compute_next_run_at,
)
from app.services.sqs_queue import SqsQueueService

router = APIRouter(prefix="/schedules", tags=["schedules"])


@router.post("", response_model=ScheduleResponse, status_code=status.HTTP_201_CREATED)
def upsert_schedule(
    payload: UpsertScheduleRequest,
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
    scheduler: SchedulerService = Depends(get_scheduler_service),
) -> ScanSchedule:
    require_feature(db, current_user.org_id, Feature.SCHEDULED_SCANS)
    account = db.scalar(
        select(AWSAccount).where(
            AWSAccount.id == payload.aws_account_id,
            AWSAccount.org_id == current_user.org_id,
        )
    )
    if not account:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="AWS account not found")
    if account.status == AccountStatus.PENDING:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="AWS account must be connected before scheduling scans",
        )

    cron = build_eventbridge_cron(payload.cadence, payload.hour_utc, payload.day_of_week)
    next_run = compute_next_run_at(payload.cadence, payload.hour_utc, payload.day_of_week)

    existing = db.scalar(
        select(ScanSchedule).where(
            ScanSchedule.aws_account_id == payload.aws_account_id,
            ScanSchedule.org_id == current_user.org_id,
        )
    )
    if existing:
        existing.cadence = payload.cadence
        existing.hour_utc = payload.hour_utc
        existing.day_of_week = payload.day_of_week
        existing.cron_expression = cron
        existing.regions = payload.regions
        existing.enabled = payload.enabled
        existing.next_run_at = next_run if payload.enabled else None
        schedule = existing
        action = "schedule.updated"
    else:
        schedule = ScanSchedule(
            org_id=current_user.org_id,
            aws_account_id=payload.aws_account_id,
            cadence=payload.cadence,
            hour_utc=payload.hour_utc,
            day_of_week=payload.day_of_week,
            cron_expression=cron,
            regions=payload.regions,
            enabled=payload.enabled,
            eventbridge_schedule_name=f"cg-scan-{str(payload.aws_account_id)[:8]}",
            next_run_at=next_run if payload.enabled else None,
        )
        db.add(schedule)
        db.flush()
        action = "schedule.created"

    scheduler.sync_eventbridge_schedule(schedule)
    record_audit_event(
        db,
        org_id=current_user.org_id,
        actor_user_id=current_user.id,
        action=action,
        target_type="scan_schedule",
        target_id=str(schedule.id),
        details={"cadence": schedule.cadence.value, "cron": cron, "enabled": schedule.enabled},
    )
    db.commit()
    db.refresh(schedule)
    return schedule


@router.get("", response_model=list[ScheduleResponse])
def list_schedules(
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN, UserRole.VIEWER)),
    db: Session = Depends(get_db),
) -> list[ScanSchedule]:
    return list(
        db.scalars(
            select(ScanSchedule)
            .where(ScanSchedule.org_id == current_user.org_id)
            .order_by(ScanSchedule.created_at.desc())
        )
    )


@router.patch("/{schedule_id}", response_model=ScheduleResponse)
def update_schedule(
    schedule_id: uuid.UUID,
    payload: UpdateScheduleRequest,
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
    scheduler: SchedulerService = Depends(get_scheduler_service),
) -> ScanSchedule:
    require_feature(db, current_user.org_id, Feature.SCHEDULED_SCANS)
    schedule = db.scalar(
        select(ScanSchedule).where(
            ScanSchedule.id == schedule_id,
            ScanSchedule.org_id == current_user.org_id,
        )
    )
    if not schedule:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Schedule not found")

    if payload.cadence is not None:
        schedule.cadence = payload.cadence
    if payload.hour_utc is not None:
        schedule.hour_utc = payload.hour_utc
    if payload.day_of_week is not None:
        schedule.day_of_week = payload.day_of_week
    if schedule.cadence == ScheduleCadence.DAILY:
        schedule.day_of_week = None
    elif not schedule.day_of_week:
        schedule.day_of_week = "MON"

    if payload.regions is not None:
        schedule.regions = payload.regions
    if payload.enabled is not None:
        schedule.enabled = payload.enabled

    schedule.cron_expression = build_eventbridge_cron(
        schedule.cadence, schedule.hour_utc, schedule.day_of_week
    )
    schedule.next_run_at = (
        compute_next_run_at(schedule.cadence, schedule.hour_utc, schedule.day_of_week)
        if schedule.enabled
        else None
    )

    scheduler.sync_eventbridge_schedule(schedule)
    record_audit_event(
        db,
        org_id=current_user.org_id,
        actor_user_id=current_user.id,
        action="schedule.updated",
        target_type="scan_schedule",
        target_id=str(schedule.id),
        details={"enabled": schedule.enabled, "cron": schedule.cron_expression},
    )
    db.commit()
    db.refresh(schedule)
    return schedule


@router.delete("/{schedule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_schedule(
    schedule_id: uuid.UUID,
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
    scheduler: SchedulerService = Depends(get_scheduler_service),
) -> None:
    schedule = db.scalar(
        select(ScanSchedule).where(
            ScanSchedule.id == schedule_id,
            ScanSchedule.org_id == current_user.org_id,
        )
    )
    if not schedule:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Schedule not found")

    scheduler.delete_eventbridge_schedule(schedule)
    record_audit_event(
        db,
        org_id=current_user.org_id,
        actor_user_id=current_user.id,
        action="schedule.deleted",
        target_type="scan_schedule",
        target_id=str(schedule.id),
    )
    db.delete(schedule)
    db.commit()


@router.post("/dispatch-due", response_model=dict[str, list[uuid.UUID]])
def dispatch_due(
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
    scheduler: SchedulerService = Depends(get_scheduler_service),
    sqs: SqsQueueService = Depends(get_sqs_service),
) -> dict[str, list[uuid.UUID]]:
    job_ids = scheduler.dispatch_due_schedules(db, sqs)
    return {"enqueued_scan_job_ids": job_ids}
