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
from app.models.remediation_job import RemediationJob, RemediationStatus
from app.services.aws_sts import AwsStsService
from app.services.entitlements import Feature, has_feature
from app.services.kms import KmsEncryptionService
from app.services.remediation_runner import RemediationRunnerService
from app.services.sqs_queue import SqsQueueService

logger = logging.getLogger(__name__)


class RemediationWorker:
    """SQS consumer that executes approved/auto AWS remediation jobs."""

    def __init__(
        self,
        *,
        sqs: SqsQueueService,
        runner: RemediationRunnerService,
        session_factory=SessionLocal,
    ) -> None:
        self._sqs = sqs
        self._runner = runner
        self._session_factory = session_factory
        self._running = True

    def stop(self) -> None:
        self._running = False

    def process_message_body(self, db: Session, body: dict[str, Any]) -> RemediationJob | None:
        job_id = uuid.UUID(body["remediation_job_id"])
        job = db.get(RemediationJob, job_id)
        if not job:
            logger.warning("RemediationJob %s not found; skipping", job_id)
            return None
        required = Feature.AUTO_MODE if job.approved_by_user_id is None else Feature.APPROVAL_QUEUE
        if not has_feature(db, job.org_id, required):
            job.status = RemediationStatus.FAILED
            job.error_message = "Remediation paused: active Growth or Team subscription required"
            db.commit()
            return job
        return self._runner.execute_job(
            db,
            job=job,
            actor_user_id=job.approved_by_user_id or job.requested_by_user_id,
        )

    def poll_once(self, wait_time_seconds: int = 20) -> int:
        processed = 0
        messages = self._sqs.receive_remediation_messages(
            max_messages=5, wait_time_seconds=wait_time_seconds
        )
        for msg in messages:
            receipt = msg["ReceiptHandle"]
            try:
                body = json.loads(msg["Body"])
                with self._session_factory() as db:
                    self.process_message_body(db, body)
                self._sqs.delete_remediation_message(receipt)
                processed += 1
            except Exception:
                logger.exception(
                    "Failed processing SQS remediation message %s", msg.get("MessageId")
                )
        return processed

    def run_forever(self) -> None:
        logger.info("CostGuard remediation worker started.")
        while self._running:
            try:
                self.poll_once(wait_time_seconds=20)
            except Exception:
                logger.exception("Remediation worker poll loop error")
                time.sleep(2)
        logger.info("CostGuard remediation worker stopped.")


def main() -> None:
    settings = get_settings()
    configure_logging(settings.LOG_LEVEL)
    worker = RemediationWorker(
        sqs=SqsQueueService(),
        runner=RemediationRunnerService(
            kms=KmsEncryptionService(),
            sts=AwsStsService(),
        ),
    )
    signal.signal(signal.SIGTERM, lambda *_: worker.stop())
    signal.signal(signal.SIGINT, lambda *_: worker.stop())
    worker.run_forever()


if __name__ == "__main__":
    main()
