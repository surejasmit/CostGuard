"""CostGuard Phase 8 Chaos Test Suite.

Exercises three failure modes against the real application code & moto AWS mocks:
1. Worker crash mid-processing (SQS visibility redelivery + idempotent scan persistence)
2. AWS API throttling (exponential backoff & retry recovery)
3. Database outage & failover recovery (/api/v1/health/ready 503 -> 200)
"""

from __future__ import annotations

import json
import os
import sys
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///:memory:")
os.environ.setdefault("JWT_SECRET_KEY", "chaos-test-secret-key-at-least-32-bytes")
os.environ.setdefault("AWS_ACCESS_KEY_ID", "testing")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "testing")
os.environ.setdefault("AWS_REGION", "us-east-1")
os.environ.pop("AWS_ENDPOINT_URL", None)

import boto3
from botocore.exceptions import ClientError
from fastapi.testclient import TestClient
from moto import mock_aws
from sqlalchemy import create_engine, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import get_kms_service, get_pricing_service, get_sqs_service, get_sts_service
from app.core.middleware import limiter
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.finding import Finding
from app.models.scan_job import ScanJob
from app.scanners.base import with_backoff
from app.services.aws_sts import AwsStsService
from app.services.kms import KmsEncryptionService
from app.services.pricing import PricingService
from app.services.scan_runner import ScanRunnerService
from app.services.scheduler import SchedulerService
from app.services.sqs_queue import SqsQueueService
from app.workers.scan_worker import ScanWorker


def run_chaos_suite() -> dict[str, object]:
    results: dict[str, object] = {}

    with mock_aws():
        engine = create_engine(
            "sqlite+pysqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(bind=engine)
        SessionFactory = sessionmaker(bind=engine, expire_on_commit=False)

        kms_client = boto3.client("kms", region_name="us-east-1")
        key_id = kms_client.create_key(Description="chaos-key")["KeyMetadata"]["KeyId"]
        kms_client.create_alias(AliasName="alias/costguard-data-key", TargetKeyId=key_id)
        iam_client = boto3.client("iam", region_name="us-east-1")
        sts_client = boto3.client("sts", region_name="us-east-1")
        sqs_client = boto3.client("sqs", region_name="us-east-1")
        q_url = sqs_client.create_queue(QueueName="chaos-scan-jobs", Attributes={"VisibilityTimeout": "1"})["QueueUrl"]

        kms_svc = KmsEncryptionService(kms_client=kms_client, key_id="alias/costguard-data-key")
        sts_svc = AwsStsService(sts_client=sts_client)
        sqs_svc = SqsQueueService(sqs_client=sqs_client, queue_url=q_url)

        def _get_db():
            db = SessionFactory()
            try:
                yield db
            finally:
                db.close()

        limiter.enabled = False
        app.dependency_overrides[get_db] = _get_db
        app.dependency_overrides[get_kms_service] = lambda: kms_svc
        app.dependency_overrides[get_sts_service] = lambda: sts_svc
        app.dependency_overrides[get_sqs_service] = lambda: sqs_svc
        app.dependency_overrides[get_pricing_service] = lambda: PricingService(enable_remote_api=False)

        with TestClient(app) as client:
            reg = client.post(
                "/api/v1/auth/register",
                json={
                    "email": "chaos@costguard.io",
                    "password": "ChaosPassword123!",
                    "full_name": "Chaos Lead",
                    "organization_name": "Chaos Org",
                },
            )
            headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
            init = client.post("/api/v1/accounts/onboarding", headers=headers, json={"name": "Chaos AWS"}).json()
            acct_id = init["account_id"]
            ext_id = init["external_id"]

            role = iam_client.create_role(
                RoleName="ChaosScanRole",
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
            client.post(
                f"/api/v1/accounts/{acct_id}/connect",
                headers=headers,
                json={"role_arn": role["Role"]["Arn"]},
            )

            ec2 = boto3.client("ec2", region_name="us-east-1")
            ec2.create_volume(AvailabilityZone="us-east-1a", Size=50, VolumeType="gp3")
            ec2.allocate_address(Domain="vpc")

            # --- CHAOS 1: Kill worker mid-processing ---
            scan_resp = client.post(
                "/api/v1/scans?async_mode=true",
                headers=headers,
                json={"aws_account_id": acct_id, "regions": ["us-east-1"]},
            )
            job_id = scan_resp.json()["id"]

            class CrashRunner(ScanRunnerService):
                def execute_job(self, *args, **kwargs):
                    raise RuntimeError("Simulated SIGKILL / OOM worker crash")

            crashing_worker = ScanWorker(
                sqs=sqs_svc,
                runner=CrashRunner(kms=kms_svc, sts=sts_svc, pricing=PricingService(enable_remote_api=False)),
                scheduler=SchedulerService(),
                session_factory=SessionFactory,
            )
            processed_crashed = crashing_worker.poll_once(wait_time_seconds=0)
            assert processed_crashed == 0
            time.sleep(1.2)  # Wait for SQS 1s visibility timeout redelivery

            healthy_worker = ScanWorker(
                sqs=sqs_svc,
                runner=ScanRunnerService(kms=kms_svc, sts=sts_svc, pricing=PricingService(enable_remote_api=False)),
                scheduler=SchedulerService(),
                session_factory=SessionFactory,
            )
            processed_recovered = healthy_worker.poll_once(wait_time_seconds=0)
            assert processed_recovered == 1
            with SessionFactory() as db:
                job = db.get(ScanJob, uuid.UUID(job_id))
                findings_count = len(list(db.scalars(select(Finding))))
                assert job is not None and job.status.value == "completed"
                assert findings_count == 3  # 1 unattached EBS + 1 untagged EBS + 1 EIP
            results["worker_kill_recovery"] = {
                "passed": True,
                "redelivered_after_s": 1.2,
                "findings_persisted": findings_count,
            }

            # --- CHAOS 2: AWS API throttling ---
            attempts = {"n": 0}
            t0 = time.perf_counter()

            def flaky_aws_call():
                attempts["n"] += 1
                if attempts["n"] <= 3:
                    raise ClientError(
                        {"Error": {"Code": "Throttling", "Message": "Rate exceeded"}},
                        "DescribeVolumes",
                    )
                return "recovered"

            outcome = with_backoff(flaky_aws_call, max_attempts=5, base_delay=0.05)
            elapsed_ms = (time.perf_counter() - t0) * 1000
            assert outcome == "recovered"
            results["aws_api_throttling"] = {
                "passed": True,
                "attempts": attempts["n"],
                "backoff_elapsed_ms": round(elapsed_ms, 2),
            }

            # --- CHAOS 3: DB Failover / Outage ---
            class BrokenDb:
                def execute(self, *_args, **_kwargs):
                    raise OperationalError("SELECT 1", {}, Exception("DB connection lost"))

                def close(self):
                    pass

            app.dependency_overrides[get_db] = lambda: BrokenDb()
            down_resp = client.get("/api/v1/health/ready")
            assert down_resp.status_code == 503

            app.dependency_overrides[get_db] = _get_db
            up_resp = client.get("/api/v1/health/ready")
            assert up_resp.status_code == 200
            results["db_failover_readiness"] = {
                "passed": True,
                "status_during_outage": down_resp.status_code,
                "status_after_recovery": up_resp.status_code,
            }

        app.dependency_overrides.clear()
        limiter.enabled = True

    return results


if __name__ == "__main__":
    summary = run_chaos_suite()
    print(json.dumps(summary, indent=2))
