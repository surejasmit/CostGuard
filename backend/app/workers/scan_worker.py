import json
import logging
import signal
import time
import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.session import SessionLocal
from app.models.aws_account import AccountStatus, AWSAccount
from app.models.scan_job import ScanJob, ScanStatus, ScanTrigger
from app.services.aws_sts import AwsStsService
from app.services.entitlements import Feature, has_feature
from app.services.kms import KmsEncryptionService
from app.services.notifications import NotificationService
from app.services.pricing import PricingService
from app.services.scan_runner import ScanRunnerService
from app.services.scheduler import SchedulerService
from app.services.sqs_queue import SqsQueueService

logger = logging.getLogger(__name__)


class ScanWorker:
    """SQS consumer that executes queued AWS waste scans."""

    def __init__(
        self,
        *,
        sqs: SqsQueueService,
        runner: ScanRunnerService,
        scheduler: SchedulerService | None = None,
        session_factory=SessionLocal,
    ) -> None:
        self._sqs = sqs
        self._runner = runner
        self._scheduler = scheduler or SchedulerService()
        self._session_factory = session_factory
        self._running = True

    def stop(self) -> None:
        self._running = False

    def process_message_body(self, db: Session, body: dict[str, Any]) -> ScanJob | None:
        regions = body.get("regions")

        # Case 1: API or local scheduler pre-created a ScanJob row
        if "scan_job_id" in body:
            job = db.get(ScanJob, uuid.UUID(body["scan_job_id"]))
            if not job:
                logger.warning("ScanJob %s not found; skipping", body["scan_job_id"])
                return None
            if job.status not in {ScanStatus.PENDING, ScanStatus.RUNNING}:
                logger.info("ScanJob %s already %s; skipping", job.id, job.status.value)
                return job
            account = db.get(AWSAccount, job.aws_account_id)
            if not account:
                logger.warning("AWSAccount %s missing for ScanJob %s", job.aws_account_id, job.id)
                return None
            if job.trigger == ScanTrigger.SCHEDULED and not has_feature(
                db, account.org_id, Feature.SCHEDULED_SCANS
            ):
                job.status = ScanStatus.FAILED
                job.error_message = "Scheduled scans paused: Growth or Team plan required"
                db.commit()
                return job
            return self._runner.execute_job(
                db,
                job=job,
                account=account,
                actor_user_id=job.triggered_by_user_id,
                regions=regions,
            )

        # Case 2: Direct EventBridge Scheduler payload (no pre-created ScanJob)
        if "aws_account_id" in body:
            account = db.get(AWSAccount, uuid.UUID(body["aws_account_id"]))
            if not account or account.status == AccountStatus.PENDING:
                logger.warning("Scheduled account %s not connected", body["aws_account_id"])
                return None
            if not has_feature(db, account.org_id, Feature.SCHEDULED_SCANS):
                logger.info("Scheduled scan skipped for account %s: plan inactive", account.id)
                return None
            return self._runner.run_scan(
                db,
                account=account,
                actor_user_id=None,
                trigger=ScanTrigger.SCHEDULED,
                regions=regions,
            )

        raise ValueError("Unrecognized SQS scan message payload")

    def poll_once(self, wait_time_seconds: int = 20) -> int:
        processed = 0
        with self._session_factory() as db:
            self._scheduler.dispatch_due_schedules(db, self._sqs)

        messages = self._sqs.receive_messages(max_messages=5, wait_time_seconds=wait_time_seconds)
        for msg in messages:
            receipt = msg["ReceiptHandle"]
            try:
                body = json.loads(msg["Body"])
                with self._session_factory() as db:
                    self.process_message_body(db, body)
                self._sqs.delete_message(receipt)
                processed += 1
            except Exception:
                # Leave message un-deleted so SQS VisibilityTimeout retries & routes to DLQ
                logger.exception("Failed processing SQS scan message %s", msg.get("MessageId"))
        return processed

    def run_forever(self) -> None:
        logger.info("CostGuard scan worker started.")
        while self._running:
            try:
                self.poll_once(wait_time_seconds=20)
            except Exception:
                logger.exception("Scan worker poll loop error")
                time.sleep(2)
        logger.info("CostGuard scan worker stopped.")


def main() -> None:
    settings = get_settings()
    configure_logging(settings.LOG_LEVEL)
    kms = KmsEncryptionService()
    sqs = SqsQueueService()
    worker = ScanWorker(
        sqs=sqs,
        runner=ScanRunnerService(
            kms=kms,
            sts=AwsStsService(),
            pricing=PricingService(),
            sqs=sqs,
        ),
        scheduler=SchedulerService(notifications=NotificationService(kms=kms)),
    )
    signal.signal(signal.SIGTERM, lambda *_: worker.stop())
    signal.signal(signal.SIGINT, lambda *_: worker.stop())
    worker.run_forever()


if __name__ == "__main__":
    main()
