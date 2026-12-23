import contextlib
import json
import uuid

import boto3
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.attribution import (
    AttributionConfidence,
    AttributionMethod,
    OwnerType,
    ResourceAttribution,
)
from app.services.attribution import CostAttributionService
from app.services.aws_sts import AwsStsService
from app.services.cloudtrail_attribution import CloudTrailAttributionLookup
from app.services.kms import KmsEncryptionService
from app.services.pricing import PricingService
from app.services.scan_runner import ScanRunnerService
from app.services.sqs_queue import SqsQueueService
from app.workers.attribution_worker import AttributionWorker


def test_post_scan_sqs_attribution_worker_and_async_refresh(
    client: TestClient,
    db_session: Session,
    aws_mocks: dict[str, object],
    monkeypatch,
) -> None:
    # Provision SQS attribution queue + DLQ in mocked SQS
    sqs_client = boto3.client("sqs", region_name="us-east-1")
    dlq_url = sqs_client.create_queue(QueueName="costguard-attribution-dlq")["QueueUrl"]
    dlq_arn = sqs_client.get_queue_attributes(QueueUrl=dlq_url, AttributeNames=["QueueArn"])[
        "Attributes"
    ]["QueueArn"]
    queue_url = sqs_client.create_queue(
        QueueName="costguard-attribution-jobs",
        Attributes={
            "RedrivePolicy": json.dumps({"deadLetterTargetArn": dlq_arn, "maxReceiveCount": "3"})
        },
    )["QueueUrl"]
    sqs_svc = SqsQueueService(sqs_client=sqs_client, attribution_queue_url=queue_url)

    settings = get_settings()
    monkeypatch.setattr(settings, "ATTRIBUTION_ASYNC_ENABLED", True)

    # Register org and connect AWS account
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "phaseb@costguard.io",
            "password": "StrongPassword123!",
            "full_name": "Phase B Owner",
            "organization_name": "Phase B Org",
        },
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    init = client.post(
        "/api/v1/accounts/onboarding",
        headers=headers,
        json={"name": "4-User Sandbox", "enable_remediation": False},
    ).json()
    acct_id = init["account_id"]
    role = aws_mocks["iam"].create_role(
        RoleName=f"CostGuardPhaseB-{acct_id[:8]}",
        AssumeRolePolicyDocument=json.dumps(
            {
                "Version": "2012-10-17",
                "Statement": [
                    {
                        "Effect": "Allow",
                        "Principal": {"AWS": "arn:aws:iam::123456789012:root"},
                        "Action": "sts:AssumeRole",
                        "Condition": {"StringEquals": {"sts:ExternalId": init["external_id"]}},
                    }
                ],
            }
        ),
    )
    conn = client.post(
        f"/api/v1/accounts/{acct_id}/connect",
        headers=headers,
        json={"role_arn": role["Role"]["Arn"]},
    )
    assert conn.status_code == 200

    # Launch resources simulating 4 IAM users (tagged + untagged EIP/volume resolved via CloudTrail)
    ec2 = boto3.client("ec2", region_name="us-east-1")
    ec2.run_instances(
        ImageId="ami-12345678",
        MinCount=1,
        MaxCount=1,
        InstanceType="t3.micro",
        TagSpecifications=[
            {"ResourceType": "instance", "Tags": [{"Key": "Owner", "Value": "cg-attr-alice"}]},
            {"ResourceType": "volume", "Tags": [{"Key": "Owner", "Value": "cg-attr-alice"}]},
        ],
    )
    bob_vol = ec2.create_volume(AvailabilityZone="us-east-1a", Size=10, VolumeType="gp3")[
        "VolumeId"
    ]
    carol_eip = ec2.allocate_address(Domain="vpc")["AllocationId"]
    dave_vol = ec2.create_volume(
        AvailabilityZone="us-east-1a",
        Size=5,
        VolumeType="gp3",
        TagSpecifications=[
            {"ResourceType": "volume", "Tags": [{"Key": "CreatedBy", "Value": "cg-attr-dave"}]}
        ],
    )["VolumeId"]

    # Wire ScanRunner with SQS service so scan completion triggers attribution queue
    from app.models.aws_account import AWSAccount

    account_row = db_session.query(AWSAccount).filter_by(id=uuid.UUID(acct_id)).one()
    kms = KmsEncryptionService(kms_client=aws_mocks["kms"], key_id="alias/costguard-data-key")
    sts = AwsStsService(sts_client=aws_mocks["sts"])
    pricing = PricingService(enable_remote_api=False)
    runner = ScanRunnerService(kms=kms, sts=sts, pricing=pricing, sqs=sqs_svc)
    runner.run_scan(db_session, account=account_row, actor_user_id=None, regions=["us-east-1"])

    # Run AttributionWorker against queued SQS message using CloudTrail lookup for untagged items
    class _SimCloudTrailLookup(CloudTrailAttributionLookup):
        def lookup_creation_owner(self, ctx, *, resource_id, **kwargs):
            if resource_id == bob_vol:
                return (
                    "cg-attr-bob",
                    OwnerType.IAM_USER,
                    AttributionMethod.CLOUDTRAIL,
                    AttributionConfidence.MEDIUM,
                    {
                        "source": "cloudtrail",
                        "event_name": "CreateVolume",
                        "raw_identity": "cg-attr-bob",
                    },
                )
            if resource_id == carol_eip:
                return (
                    "cg-attr-carol",
                    OwnerType.IAM_USER,
                    AttributionMethod.CLOUDTRAIL,
                    AttributionConfidence.MEDIUM,
                    {
                        "source": "cloudtrail",
                        "event_name": "AllocateAddress",
                        "raw_identity": "cg-attr-carol",
                    },
                )
            return super().lookup_creation_owner(ctx, resource_id=resource_id, **kwargs)

    attr_svc = CostAttributionService(
        kms=kms,
        sts=sts,
        pricing=pricing,
        cloudtrail_lookup=_SimCloudTrailLookup(min_interval_seconds=0.0),
    )
    worker = AttributionWorker(
        sqs=sqs_svc,
        attribution=attr_svc,
        session_factory=lambda: contextlib.nullcontext(db_session),
    )
    processed = worker.poll_once(wait_time_seconds=0)
    assert processed == 1

    # Verify >= 90% attributed across the 4 IAM users
    summary = client.get(f"/api/v1/accounts/{acct_id}/attribution/summary", headers=headers)
    assert summary.status_code == 200
    assert float(summary.json()["attributed_pct"]) >= 90.0
    methods = {b["key"]: b["count"] for b in summary.json()["by_method"]}
    assert methods.get("tag", 0) >= 2
    assert methods.get("cloudtrail", 0) >= 2

    owners_resp = client.get(f"/api/v1/accounts/{acct_id}/owners", headers=headers)
    owner_names = {o["owner"] for o in owners_resp.json()["items"]}
    assert {"cg-attr-alice", "cg-attr-bob", "cg-attr-carol", "cg-attr-dave"}.issubset(owner_names)
    dave_row = db_session.query(ResourceAttribution).filter_by(resource_id=dave_vol).one()
    assert dave_row.owner == "cg-attr-dave"

    # Bad message in SQS stays un-deleted so DLQ redrive handles failures
    sqs_client.send_message(QueueUrl=queue_url, MessageBody="not-json")
    assert worker.poll_once(wait_time_seconds=0) == 0

    # Test async POST /attribution/refresh + X-Idempotency-Key
    from app.api.deps import get_sqs_service
    from app.main import app

    app.dependency_overrides[get_sqs_service] = lambda: sqs_svc
    try:
        r1 = client.post(
            f"/api/v1/accounts/{acct_id}/attribution/refresh?async_mode=true",
            headers={**headers, "X-Idempotency-Key": "attr-idem-1"},
        )
        r2 = client.post(
            f"/api/v1/accounts/{acct_id}/attribution/refresh?async_mode=true",
            headers={**headers, "X-Idempotency-Key": "attr-idem-1"},
        )
        assert r1.status_code == 200
        assert r1.json()["status"] == "queued"
        assert r1.json()["message_id"] == r2.json()["message_id"]
    finally:
        app.dependency_overrides.pop(get_sqs_service, None)
