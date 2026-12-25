import json
import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.aws_account import AccountStatus, AWSAccount
from app.models.scan_job import ScanJob, ScanStatus, ScanTrigger
from app.models.scan_schedule import ScanSchedule, ScheduleCadence
from app.services.audit import record_audit_event
from app.services.entitlements import Feature, has_feature
from app.services.kms import _build_boto_kwargs
from app.services.sqs_queue import SqsQueueService

logger = logging.getLogger(__name__)

_DAY_TO_WEEKDAY_NUM = {
    "MON": 0,
    "TUE": 1,
    "WED": 2,
    "THU": 3,
    "FRI": 4,
    "SAT": 5,
    "SUN": 6,
}


def build_eventbridge_cron(
    cadence: ScheduleCadence,
    hour_utc: int,
    day_of_week: str | None = None,
) -> str:
    if cadence == ScheduleCadence.DAILY:
        return f"cron(0 {hour_utc} * * ? *)"
    dow = (day_of_week or "MON").upper()
    if dow not in _DAY_TO_WEEKDAY_NUM:
        raise ValueError("day_of_week must be one of MON, TUE, WED, THU, FRI, SAT, SUN")
    return f"cron(0 {hour_utc} ? * {dow} *)"


def compute_next_run_at(
    cadence: ScheduleCadence,
    hour_utc: int,
    day_of_week: str | None = None,
    from_time: datetime | None = None,
) -> datetime:
    now = from_time or datetime.now(UTC)
    candidate = now.replace(hour=hour_utc, minute=0, second=0, microsecond=0)
    if cadence == ScheduleCadence.DAILY:
        if candidate <= now:
            candidate += timedelta(days=1)
        return candidate

    target_wd = _DAY_TO_WEEKDAY_NUM[(day_of_week or "MON").upper()]
    days_ahead = (target_wd - now.weekday()) % 7
    candidate = candidate + timedelta(days=days_ahead)
    if candidate <= now:
        candidate += timedelta(days=7)
    return candidate


class SchedulerService:
    """Manages EventBridge Scheduler rules and dispatches due scheduled scans."""

    def __init__(
        self,
        scheduler_client: Any | None = None,
        notifications: Any | None = None,
    ) -> None:
        self._client = scheduler_client
        self._notifications = notifications

    def _get_client(self) -> Any:
        if self._client is None:
            self._client = boto3.client("scheduler", **_build_boto_kwargs())
        return self._client

    def sync_eventbridge_schedule(self, schedule: ScanSchedule) -> None:
        settings = get_settings()
        if not settings.EVENTBRIDGE_SCHEDULER_ENABLED:
            return
        client = self._get_client()
        payload = {
            "source": "eventbridge_scheduler",
            "schedule_id": str(schedule.id),
            "org_id": str(schedule.org_id),
            "aws_account_id": str(schedule.aws_account_id),
            "regions": schedule.regions,
        }
        kwargs: dict[str, Any] = {
            "Name": schedule.eventbridge_schedule_name,
            "GroupName": settings.EVENTBRIDGE_SCHEDULER_GROUP,
            "ScheduleExpression": schedule.cron_expression,
            "ScheduleExpressionTimezone": "UTC",
            "FlexibleTimeWindow": {"Mode": "OFF"},
            "State": "ENABLED" if schedule.enabled else "DISABLED",
            "Target": {
                "Arn": settings.SQS_SCAN_QUEUE_ARN,
                "RoleArn": settings.EVENTBRIDGE_ROLE_ARN,
                "Input": json.dumps(payload),
            },
        }
        try:
            client.get_schedule(
                Name=schedule.eventbridge_schedule_name,
                GroupName=settings.EVENTBRIDGE_SCHEDULER_GROUP,
            )
            client.update_schedule(**kwargs)
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            if code == "ResourceNotFoundException":
                client.create_schedule(**kwargs)
            else:
                raise

    def delete_eventbridge_schedule(self, schedule: ScanSchedule) -> None:
        settings = get_settings()
        if not settings.EVENTBRIDGE_SCHEDULER_ENABLED:
            return
        try:
            self._get_client().delete_schedule(
                Name=schedule.eventbridge_schedule_name,
                GroupName=settings.EVENTBRIDGE_SCHEDULER_GROUP,
            )
        except (ClientError, BotoCoreError) as exc:
            logger.warning("Failed deleting EventBridge schedule: %s", type(exc).__name__)

    def dispatch_due_schedules(
        self,
        db: Session,
        sqs: SqsQueueService,
        *,
        now: datetime | None = None,
    ) -> list[uuid.UUID]:
        current_time = now or datetime.now(UTC)
        due = list(
            db.scalars(
                select(ScanSchedule).where(
                    ScanSchedule.enabled.is_(True),
                    ScanSchedule.next_run_at.is_not(None),
                    ScanSchedule.next_run_at <= current_time,
                )
            )
        )
        enqueued_job_ids: list[uuid.UUID] = []
        pending_sqs_messages: list[tuple[uuid.UUID, uuid.UUID, uuid.UUID, list[str] | None]] = []

        for sched in due:
            if not has_feature(db, sched.org_id, Feature.SCHEDULED_SCANS):
                logger.info("Skipping scheduled scan %s (org lacks Growth/Team entitlement)", sched.id)
                continue
            account = db.get(AWSAccount, sched.aws_account_id)
            if not account or account.status == AccountStatus.PENDING:
                continue

            job = ScanJob(
                org_id=sched.org_id,
                aws_account_id=sched.aws_account_id,
                triggered_by_user_id=None,
                trigger=ScanTrigger.SCHEDULED,
                status=ScanStatus.PENDING,
            )
            db.add(job)
            db.flush()

            pending_sqs_messages.append((job.id, sched.org_id, sched.aws_account_id, sched.regions))

            sched.last_run_at = current_time
            sched.next_run_at = compute_next_run_at(
                sched.cadence,
                sched.hour_utc,
                sched.day_of_week,
                from_time=current_time,
            )
            record_audit_event(
                db,
                org_id=sched.org_id,
                actor_user_id=None,
                action="schedule.dispatched",
                target_type="scan_job",
                target_id=str(job.id),
                details={"schedule_id": str(sched.id), "aws_account_id": str(sched.aws_account_id)},
            )
            enqueued_job_ids.append(job.id)

        if enqueued_job_ids:
            db.commit()
            for jid, oid, aid, regs in pending_sqs_messages:
                sqs.publish_scan_job(
                    scan_job_id=jid,
                    org_id=oid,
                    aws_account_id=aid,
                    regions=regs,
                )
            if self._notifications is not None:
                from app.services.owner_digest import OwnerDigestService

                digest_svc = OwnerDigestService(notifications=self._notifications)
                for sched in due:
                    if sched.cadence == ScheduleCadence.WEEKLY and has_feature(
                        db, sched.org_id, Feature.WEEKLY_DIGESTS
                    ):
                        acct = db.get(AWSAccount, sched.aws_account_id)
                        if acct and acct.status != AccountStatus.PENDING:
                            try:
                                digest_svc.send_weekly_digests(db, account=acct)
                            except Exception as exc:
                                logger.warning(
                                    "Weekly digest failed for %s: %s",
                                    acct.id,
                                    type(exc).__name__,
                                )
        return enqueued_job_ids
