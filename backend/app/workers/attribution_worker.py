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
from app.services.attribution import CostAttributionService
from app.services.aws_sts import AwsStsService
from app.services.cache import invalidate_org_cache
from app.services.kms import KmsEncryptionService
from app.services.pricing import PricingService
from app.services.sqs_queue import SqsQueueService

logger = logging.getLogger(__name__)


class AttributionWorker:
    """SQS consumer that executes idempotent, rate-limit-aware cost attribution refreshes."""

    def __init__(
        self,
        *,
        sqs: SqsQueueService,
        attribution: CostAttributionService,
        session_factory=SessionLocal,
    ) -> None:
        self._sqs = sqs
        self._attribution = attribution
        self._session_factory = session_factory
        self._running = True

    def stop(self) -> None:
        self._running = False

    def process_message_body(self, db: Session, body: dict[str, Any]) -> dict[str, Any] | None:
        raw_acct_id = body.get("aws_account_id") or body.get("account_id")
        if not raw_acct_id:
            raise ValueError("Unrecognized SQS attribution message payload: missing aws_account_id")

        account = db.get(AWSAccount, uuid.UUID(str(raw_acct_id)))
        if not account or account.status == AccountStatus.PENDING or not account.role_arn_encrypted:
            logger.warning("Attribution target account %s not connected; skipping", raw_acct_id)
            return None

        raw_actor = body.get("actor_user_id")
        actor_user_id = uuid.UUID(str(raw_actor)) if raw_actor else None
        regions = body.get("regions")

        result = self._attribution.refresh_account_attribution(
            db,
            account=account,
            actor_user_id=actor_user_id,
            regions=regions,
        )
        invalidate_org_cache(account.org_id)
        return result

    def poll_once(self, wait_time_seconds: int = 20) -> int:
        processed = 0
        messages = self._sqs.receive_attribution_messages(
            max_messages=5, wait_time_seconds=wait_time_seconds
        )
        for msg in messages:
            receipt = msg["ReceiptHandle"]
            try:
                body = json.loads(msg["Body"])
                with self._session_factory() as db:
                    self.process_message_body(db, body)
                self._sqs.delete_attribution_message(receipt)
                processed += 1
            except Exception:
                # Leave receipt intact so SQS VisibilityTimeout retries and routes to DLQ
                logger.exception(
                    "Failed processing SQS attribution message %s", msg.get("MessageId")
                )
        return processed

    def run_forever(self) -> None:
        logger.info("CostGuard attribution worker started.")
        while self._running:
            try:
                self.poll_once(wait_time_seconds=20)
            except Exception:
                logger.exception("Attribution worker poll loop error")
                time.sleep(2)
        logger.info("CostGuard attribution worker stopped.")


def main() -> None:
    settings = get_settings()
    configure_logging(settings.LOG_LEVEL)
    worker = AttributionWorker(
        sqs=SqsQueueService(),
        attribution=CostAttributionService(
            kms=KmsEncryptionService(),
            sts=AwsStsService(),
            pricing=PricingService(),
        ),
    )
    signal.signal(signal.SIGTERM, lambda *_: worker.stop())
    signal.signal(signal.SIGINT, lambda *_: worker.stop())
    worker.run_forever()


if __name__ == "__main__":
    main()
