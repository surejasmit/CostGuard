import json
import logging
import uuid
from typing import Any

from app.core.config import get_settings
from app.services.kms import _build_boto_session

logger = logging.getLogger(__name__)


class SqsQueueService:
    """Publishes and consumes scan job messages via AWS SQS (or LocalStack)."""

    def __init__(
        self,
        sqs_client: Any | None = None,
        queue_url: str | None = None,
        remediation_queue_url: str | None = None,
        attribution_queue_url: str | None = None,
    ) -> None:
        settings = get_settings()
        if sqs_client is not None:
            self._client = sqs_client
        else:
            kwargs: dict[str, Any] = {"region_name": settings.AWS_REGION}
            if settings.AWS_ENDPOINT_URL:
                kwargs["endpoint_url"] = settings.AWS_ENDPOINT_URL
            self._client = _build_boto_session().client("sqs", **kwargs)
        self._queue_url = queue_url or settings.SQS_SCAN_QUEUE_URL
        self._remediation_queue_url = remediation_queue_url or settings.SQS_REMEDIATION_QUEUE_URL
        self._attribution_queue_url = attribution_queue_url or settings.SQS_ATTRIBUTION_QUEUE_URL

    def publish_scan_job(
        self,
        *,
        scan_job_id: uuid.UUID,
        org_id: uuid.UUID,
        aws_account_id: uuid.UUID,
        regions: list[str] | None = None,
    ) -> str:
        payload = {
            "scan_job_id": str(scan_job_id),
            "org_id": str(org_id),
            "aws_account_id": str(aws_account_id),
            "regions": regions,
        }
        resp = self._client.send_message(
            QueueUrl=self._queue_url,
            MessageBody=json.dumps(payload),
            MessageAttributes={
                "JobType": {"DataType": "String", "StringValue": "aws_waste_scan"},
            },
        )
        return str(resp["MessageId"])

    def receive_messages(
        self,
        max_messages: int = 5,
        wait_time_seconds: int = 20,
    ) -> list[dict[str, Any]]:
        resp = self._client.receive_message(
            QueueUrl=self._queue_url,
            MaxNumberOfMessages=max_messages,
            WaitTimeSeconds=wait_time_seconds,
            MessageAttributeNames=["All"],
        )
        return list(resp.get("Messages", []))

    def delete_message(self, receipt_handle: str, queue_url: str | None = None) -> None:
        self._client.delete_message(
            QueueUrl=queue_url or self._queue_url,
            ReceiptHandle=receipt_handle,
        )

    def publish_remediation_job(
        self,
        *,
        remediation_job_id: uuid.UUID,
        org_id: uuid.UUID,
        aws_account_id: uuid.UUID,
    ) -> str:
        payload = {
            "remediation_job_id": str(remediation_job_id),
            "org_id": str(org_id),
            "aws_account_id": str(aws_account_id),
        }
        resp = self._client.send_message(
            QueueUrl=self._remediation_queue_url,
            MessageBody=json.dumps(payload),
            MessageAttributes={
                "JobType": {"DataType": "String", "StringValue": "aws_remediation"},
            },
        )
        return str(resp["MessageId"])

    def receive_remediation_messages(
        self,
        max_messages: int = 5,
        wait_time_seconds: int = 20,
    ) -> list[dict[str, Any]]:
        resp = self._client.receive_message(
            QueueUrl=self._remediation_queue_url,
            MaxNumberOfMessages=max_messages,
            WaitTimeSeconds=wait_time_seconds,
            MessageAttributeNames=["All"],
        )
        return list(resp.get("Messages", []))

    def delete_remediation_message(self, receipt_handle: str) -> None:
        self.delete_message(receipt_handle, queue_url=self._remediation_queue_url)

    def publish_attribution_job(
        self,
        *,
        org_id: uuid.UUID,
        aws_account_id: uuid.UUID,
        regions: list[str] | None = None,
        actor_user_id: uuid.UUID | None = None,
        scan_job_id: uuid.UUID | None = None,
    ) -> str:
        payload: dict[str, Any] = {
            "org_id": str(org_id),
            "aws_account_id": str(aws_account_id),
            "regions": regions,
            "actor_user_id": str(actor_user_id) if actor_user_id else None,
            "scan_job_id": str(scan_job_id) if scan_job_id else None,
        }
        resp = self._client.send_message(
            QueueUrl=self._attribution_queue_url,
            MessageBody=json.dumps(payload),
            MessageAttributes={
                "JobType": {"DataType": "String", "StringValue": "aws_cost_attribution"},
            },
        )
        return str(resp["MessageId"])

    def receive_attribution_messages(
        self,
        max_messages: int = 5,
        wait_time_seconds: int = 20,
    ) -> list[dict[str, Any]]:
        resp = self._client.receive_message(
            QueueUrl=self._attribution_queue_url,
            MaxNumberOfMessages=max_messages,
            WaitTimeSeconds=wait_time_seconds,
            MessageAttributeNames=["All"],
        )
        return list(resp.get("Messages", []))

    def delete_attribution_message(self, receipt_handle: str) -> None:
        self.delete_message(receipt_handle, queue_url=self._attribution_queue_url)
