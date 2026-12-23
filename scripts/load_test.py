"""CostGuard Phase 8 Load & Multi-Region Scan Benchmark Script.

Measures:
1. Concurrent API request throughput (RPS) and latency percentiles (p50, p95, p99).
2. Multi-region parallel scan duration & monthly savings discovered in a simulated AWS account.
"""

from __future__ import annotations

import json
import os
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///:memory:")
os.environ.setdefault("JWT_SECRET_KEY", "load-test-secret-key-at-least-32-bytes")
os.environ.setdefault("AWS_ACCESS_KEY_ID", "testing")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "testing")
os.environ.setdefault("AWS_REGION", "us-east-1")
os.environ.pop("AWS_ENDPOINT_URL", None)

import boto3
from fastapi.testclient import TestClient
from moto import mock_aws
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import get_kms_service, get_pricing_service, get_sts_service
from app.core.middleware import limiter
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.services.aws_sts import AwsStsService
from app.services.kms import KmsEncryptionService
from app.services.pricing import PricingService


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, int(round((pct / 100.0) * (len(ordered) - 1))))
    return ordered[idx]


def run_benchmark(total_requests: int = 200, concurrency: int = 8) -> dict[str, object]:
    with mock_aws():
        engine = create_engine(
            "sqlite+pysqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(bind=engine)
        SessionFactory = sessionmaker(bind=engine, expire_on_commit=False)

        kms_client = boto3.client("kms", region_name="us-east-1")
        key_id = kms_client.create_key(Description="load-key")["KeyMetadata"]["KeyId"]
        kms_client.create_alias(AliasName="alias/costguard-data-key", TargetKeyId=key_id)
        iam_client = boto3.client("iam", region_name="us-east-1")
        sts_client = boto3.client("sts", region_name="us-east-1")

        def _get_db():
            db = SessionFactory()
            try:
                yield db
            finally:
                db.close()

        limiter.enabled = False
        app.dependency_overrides[get_db] = _get_db
        app.dependency_overrides[get_kms_service] = lambda: KmsEncryptionService(
            kms_client=kms_client, key_id="alias/costguard-data-key"
        )
        app.dependency_overrides[get_sts_service] = lambda: AwsStsService(sts_client=sts_client)
        app.dependency_overrides[get_pricing_service] = lambda: PricingService(enable_remote_api=False)

        with TestClient(app) as client:
            reg = client.post(
                "/api/v1/auth/register",
                json={
                    "email": "load@costguard.io",
                    "password": "LoadPassword123!",
                    "full_name": "Load Lead",
                    "organization_name": "Load Org",
                },
            )
            headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
            init = client.post(
                "/api/v1/accounts/onboarding",
                headers=headers,
                json={"name": "Simulated Test AWS"},
            ).json()
            acct_id = init["account_id"]
            ext_id = init["external_id"]

            role = iam_client.create_role(
                RoleName="LoadScanRole",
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

            # Seed wasteful resources across 4 AWS regions
            regions = ["us-east-1", "us-west-2", "eu-west-1", "ap-south-1"]
            now = datetime.now(UTC)
            for reg_name in regions:
                ec2 = boto3.client("ec2", region_name=reg_name)
                cw = boto3.client("cloudwatch", region_name=reg_name)
                ec2.create_volume(AvailabilityZone=f"{reg_name}a", Size=100, VolumeType="gp3")
                ec2.allocate_address(Domain="vpc")
                inst_id = ec2.run_instances(
                    ImageId="ami-12345678", InstanceType="t3.large", MinCount=1, MaxCount=1
                )["Instances"][0]["InstanceId"]
                cw.put_metric_data(
                    Namespace="AWS/EC2",
                    MetricData=[
                        {
                            "MetricName": "CPUUtilization",
                            "Dimensions": [{"Name": "InstanceId", "Value": inst_id}],
                            "Timestamp": now - timedelta(days=1),
                            "Value": 1.1,
                        }
                    ],
                )

            # Measure multi-region parallel scan
            t_scan_start = time.perf_counter()
            scan_resp = client.post(
                "/api/v1/scans",
                headers=headers,
                json={"aws_account_id": acct_id, "regions": regions},
            )
            scan_duration_s = time.perf_counter() - t_scan_start
            scan_data = scan_resp.json()

            # Measure API read load (findings + dashboard overview)
            latencies_ms: list[float] = []
            errors = 0

            def _hit(i: int) -> tuple[float, int]:
                endpoint = "/api/v1/findings" if i % 2 == 0 else "/api/v1/dashboard/overview"
                t0 = time.perf_counter()
                r = client.get(endpoint, headers=headers)
                return (time.perf_counter() - t0) * 1000.0, r.status_code

            t_load_start = time.perf_counter()
            with ThreadPoolExecutor(max_workers=concurrency) as pool:
                for ms, code in pool.map(_hit, range(total_requests)):
                    latencies_ms.append(ms)
                    if code >= 400:
                        errors += 1
            total_load_s = time.perf_counter() - t_load_start

        app.dependency_overrides.clear()
        limiter.enabled = True

        return {
            "scan_benchmark": {
                "regions_scanned": len(regions),
                "scan_duration_seconds": round(scan_duration_s, 3),
                "findings_discovered": scan_data["findings_count"],
                "estimated_monthly_savings_usd": float(scan_data["total_monthly_savings_usd"]),
            },
            "api_load_test": {
                "total_requests": total_requests,
                "concurrency": concurrency,
                "total_duration_seconds": round(total_load_s, 3),
                "throughput_rps": round(total_requests / total_load_s, 2),
                "error_count": errors,
                "p50_ms": round(statistics.median(latencies_ms), 2),
                "p95_ms": round(percentile(latencies_ms, 95), 2),
                "p99_ms": round(percentile(latencies_ms, 99), 2),
            },
        }


if __name__ == "__main__":
    print(json.dumps(run_benchmark(), indent=2))
