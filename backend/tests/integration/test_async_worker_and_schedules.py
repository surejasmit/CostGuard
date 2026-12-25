import json
import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

import boto3
from fastapi.testclient import TestClient
from moto import mock_aws
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_scheduler_service, get_sqs_service
from app.main import app
from app.models.scan_job import ScanJob, ScanStatus
from app.models.scan_schedule import ScanSchedule
from app.services.aws_sts import AwsStsService
from app.services.kms import KmsEncryptionService
from app.services.pricing import PricingService
from app.services.scan_runner import ScanRunnerService
from app.services.scheduler import SchedulerService
from app.services.sqs_queue import SqsQueueService
from app.workers.scan_worker import ScanWorker


def _setup_account(
    client: TestClient, aws_mocks: dict[str, object], email: str
) -> tuple[dict, str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Async Owner",
            "organization_name": "Async Org",
        },
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    init = client.post(
        "/api/v1/accounts/onboarding",
        headers=headers,
        json={"name": "Async AWS"},
    )
    account_id = init.json()["account_id"]
    ext_id = init.json()["external_id"]
    role = aws_mocks["iam"].create_role(
        RoleName=f"ScanRole-{account_id[:8]}",
        AssumeRolePolicyDocument=json.dumps(
            {
                "Version": "2012-10-17",
                "Statement": [
                    {
                        "Effect": "Allow",
                        "Principal": {"AWS": "arn:aws:iam::123456789012:root"},
                        "Action": "sts:AssumeRole",
                        "Condition": {"StringEquals": {"sts:ExternalId": ext_id}},
                    }
                ],
            }
        ),
    )
    conn = client.post(
        f"/api/v1/accounts/{account_id}/connect",
        headers=headers,
        json={"role_arn": role["Role"]["Arn"]},
    )
    assert conn.json()["status"] == "connected"
    return headers, account_id


def test_async_sqs_scan_worker_and_dlq_retention(
    client: TestClient,
    db_session: Session,
    aws_mocks: dict[str, object],
) -> None:
    with mock_aws():
        sqs_client = boto3.client("sqs", region_name="us-east-1")
        dlq_url = sqs_client.create_queue(QueueName="cg-scan-dlq")["QueueUrl"]
        dlq_arn = sqs_client.get_queue_attributes(QueueUrl=dlq_url, AttributeNames=["QueueArn"])[
            "Attributes"
        ]["QueueArn"]
        queue_url = sqs_client.create_queue(
            QueueName="cg-scan-jobs",
            Attributes={
                "RedrivePolicy": json.dumps(
                    {"deadLetterTargetArn": dlq_arn, "maxReceiveCount": "2"}
                )
            },
        )["QueueUrl"]
        sqs_service = SqsQueueService(sqs_client=sqs_client, queue_url=queue_url)
        app.dependency_overrides[get_sqs_service] = lambda: sqs_service

        headers, account_id = _setup_account(client, aws_mocks, "async@worker.io")
        ec2 = boto3.client("ec2", region_name="us-east-1")
        ec2.allocate_address(Domain="vpc")

        # Enqueue async scan
        resp = client.post(
            "/api/v1/scans?async_mode=true",
            headers=headers,
            json={"aws_account_id": account_id, "regions": ["us-east-1"]},
        )
        assert resp.status_code == 201
        job_id = resp.json()["id"]
        assert resp.json()["status"] == "pending"

        # Worker picks up message and completes scan
        session_factory = sessionmaker(bind=db_session.get_bind(), expire_on_commit=False)
        worker = ScanWorker(
            sqs=sqs_service,
            runner=ScanRunnerService(
                kms=KmsEncryptionService(
                    kms_client=aws_mocks["kms"], key_id="alias/costguard-data-key"
                ),
                sts=AwsStsService(sts_client=aws_mocks["sts"]),
                pricing=PricingService(enable_remote_api=False),
            ),
            scheduler=SchedulerService(),
            session_factory=session_factory,
        )
        processed = worker.poll_once(wait_time_seconds=0)
        assert processed == 1

        job_resp = client.get(f"/api/v1/scans/{job_id}", headers=headers)
        assert job_resp.status_code == 200
        assert job_resp.json()["status"] == "completed"
        assert job_resp.json()["findings_count"] == 1

        # Queue should be empty after delete
        assert sqs_service.receive_messages(wait_time_seconds=0) == []

        # Failure path: malformed message is NOT deleted so SQS retries -> DLQ
        sqs_client.send_message(QueueUrl=queue_url, MessageBody="{not-json")
        assert worker.poll_once(wait_time_seconds=0) == 0


def test_schedules_crud_and_due_dispatch(
    client: TestClient,
    db_session: Session,
    aws_mocks: dict[str, object],
) -> None:
    with mock_aws():
        sqs_client = boto3.client("sqs", region_name="us-east-1")
        queue_url = sqs_client.create_queue(QueueName="cg-sched-jobs")["QueueUrl"]
        sqs_service = SqsQueueService(sqs_client=sqs_client, queue_url=queue_url)
        sched_service = SchedulerService(scheduler_client=MagicMock())
        app.dependency_overrides[get_sqs_service] = lambda: sqs_service
        app.dependency_overrides[get_scheduler_service] = lambda: sched_service

        from app.models.organization import PlanTier
        from app.services.entitlements import require_test_org_plan

        headers, account_id = _setup_account(client, aws_mocks, "sched@org.io")
        org_id = uuid.UUID(client.get("/api/v1/auth/me", headers=headers).json()["org_id"])
        require_test_org_plan(db_session, org_id, PlanTier.GROWTH)
        db_session.commit()

        create_resp = client.post(
            "/api/v1/schedules",
            headers=headers,
            json={
                "aws_account_id": account_id,
                "cadence": "weekly",
                "hour_utc": 4,
                "day_of_week": "FRI",
                "regions": ["us-east-1"],
            },
        )
        assert create_resp.status_code == 201, create_resp.text
        sched_data = create_resp.json()
        sched_id = sched_data["id"]
        assert sched_data["cron_expression"] == "cron(0 4 ? * FRI *)"
        assert sched_data["enabled"] is True

        # Update to daily
        patch_resp = client.patch(
            f"/api/v1/schedules/{sched_id}",
            headers=headers,
            json={"cadence": "daily", "hour_utc": 6},
        )
        assert patch_resp.status_code == 200
        assert patch_resp.json()["cron_expression"] == "cron(0 6 * * ? *)"
        assert patch_resp.json()["day_of_week"] is None

        # Force next_run_at into the past and dispatch due schedules
        db_sched = db_session.get(ScanSchedule, uuid.UUID(sched_id))
        assert db_sched is not None
        db_sched.next_run_at = datetime.now(UTC) - timedelta(minutes=5)
        db_session.commit()

        dispatch_resp = client.post("/api/v1/schedules/dispatch-due", headers=headers)
        assert dispatch_resp.status_code == 200
        job_ids = dispatch_resp.json()["enqueued_scan_job_ids"]
        assert len(job_ids) == 1

        enqueued_job = db_session.get(ScanJob, uuid.UUID(job_ids[0]))
        assert enqueued_job is not None
        assert enqueued_job.status == ScanStatus.PENDING
        assert len(sqs_service.receive_messages(wait_time_seconds=0)) == 1

        # Delete schedule
        assert client.delete(f"/api/v1/schedules/{sched_id}", headers=headers).status_code == 204
        assert client.get("/api/v1/schedules", headers=headers).json() == []
