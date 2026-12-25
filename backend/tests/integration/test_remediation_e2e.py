import json
import uuid
from datetime import UTC, datetime, timedelta

import boto3
from fastapi.testclient import TestClient
from moto import mock_aws
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_sqs_service
from app.main import app
from app.models.finding import Finding
from app.services.aws_sts import AwsStsService
from app.services.kms import KmsEncryptionService
from app.services.remediation_runner import RemediationRunnerService
from app.services.sqs_queue import SqsQueueService
from app.workers.remediation_worker import RemediationWorker


def _create_role(iam, name: str, external_id: str) -> str:
    return iam.create_role(
        RoleName=name,
        AssumeRolePolicyDocument=json.dumps(
            {
                "Version": "2012-10-17",
                "Statement": [
                    {
                        "Effect": "Allow",
                        "Principal": {"AWS": "arn:aws:iam::123456789012:root"},
                        "Action": "sts:AssumeRole",
                        "Condition": {"StringEquals": {"sts:ExternalId": external_id}},
                    }
                ],
            }
        ),
    )["Role"]["Arn"]


def test_end_to_end_connect_scan_auto_remediate_rollback_and_audit(
    client: TestClient,
    db_session: Session,
    aws_mocks: dict[str, object],
) -> None:
    with mock_aws():
        sqs_client = boto3.client("sqs", region_name="us-east-1")
        rem_queue_url = sqs_client.create_queue(QueueName="cg-rem-jobs")["QueueUrl"]
        sqs_service = SqsQueueService(sqs_client=sqs_client, remediation_queue_url=rem_queue_url)
        app.dependency_overrides[get_sqs_service] = lambda: sqs_service

        # 1. Register user + onboard & connect AWS account (scan + remediation roles)
        reg = client.post(
            "/api/v1/auth/register",
            json={
                "email": "e2e@costguard.io",
                "password": "StrongPassword123!",
                "full_name": "E2E Lead",
                "organization_name": "E2E Org",
            },
        )
        from app.models.organization import PlanTier
        from app.services.entitlements import require_test_org_plan

        assert reg.status_code == 201
        headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
        org_id = uuid.UUID(client.get("/api/v1/auth/me", headers=headers).json()["org_id"])
        require_test_org_plan(db_session, org_id, PlanTier.GROWTH)
        db_session.commit()

        init = client.post(
            "/api/v1/accounts/onboarding",
            headers=headers,
            json={"name": "E2E AWS", "enable_remediation": True},
        )
        account_id = init.json()["account_id"]
        ext_id = init.json()["external_id"]

        scan_arn = _create_role(aws_mocks["iam"], "E2EScanRole", ext_id)
        rem_arn = _create_role(aws_mocks["iam"], "E2ERemRole", ext_id)

        conn = client.post(
            f"/api/v1/accounts/{account_id}/connect",
            headers=headers,
            json={"role_arn": scan_arn, "remediation_role_arn": rem_arn},
        )
        assert conn.json()["status"] == "connected"
        assert conn.json()["remediation_verified"] is True

        # 2. Provision wasteful resources in test account
        ec2 = boto3.client("ec2", region_name="us-east-1")
        vol_id = ec2.create_volume(
            AvailabilityZone="us-east-1a",
            Size=50,
            VolumeType="gp3",
            TagSpecifications=[
                {
                    "ResourceType": "volume",
                    "Tags": [
                        {"Key": "owner", "Value": "e2e"},
                        {"Key": "environment", "Value": "dev"},
                    ],
                }
            ],
        )["VolumeId"]
        eip_alloc = ec2.allocate_address(Domain="vpc")["AllocationId"]

        # 3. Configure policies: delete_volume = AUTO (min 2 scans, 0d grace for E2E speed),
        # release_eip = APPROVAL
        assert (
            client.put(
                "/api/v1/policies/delete_volume",
                headers=headers,
                json={"mode": "auto", "grace_period_days": 0, "min_consecutive_scans": 2},
            ).status_code
            == 200
        )
        assert (
            client.put(
                "/api/v1/policies/release_eip",
                headers=headers,
                json={"mode": "approval"},
            ).status_code
            == 200
        )

        # 4. Run 2 scans so consecutive_scans == 2
        assert (
            client.post(
                "/api/v1/scans",
                headers=headers,
                json={"aws_account_id": account_id, "regions": ["us-east-1"]},
            ).status_code
            == 201
        )
        assert (
            client.post(
                "/api/v1/scans",
                headers=headers,
                json={"aws_account_id": account_id, "regions": ["us-east-1"]},
            ).status_code
            == 201
        )

        findings = client.get("/api/v1/findings", headers=headers).json()["items"]
        by_type = {f["resource_type"]: f for f in findings}
        vol_finding = by_type["ebs_volume"]
        eip_finding = by_type["elastic_ip"]
        assert vol_finding["consecutive_scans"] == 2

        # Backdate first_seen_at to simulate age if needed & verify dry-run preview
        db_vol = db_session.get(Finding, uuid.UUID(vol_finding["id"]))
        assert db_vol is not None
        db_vol.first_seen_at = datetime.now(UTC) - timedelta(days=1)
        db_session.commit()

        dry_run = client.post(
            "/api/v1/remediations/dry-run",
            headers=headers,
            json={"finding_id": vol_finding["id"]},
        )
        assert dry_run.status_code == 200
        assert dry_run.json()["dry_run"] is True
        assert dry_run.json()["policy_decision"]["outcome"] == "auto_remediate"

        # 5. Evaluate policies -> auto-remediates EBS volume (snapshotted + deleted)
        # and creates pending_approval job for EIP
        eval_resp = client.post(
            "/api/v1/remediations/evaluate",
            headers=headers,
            json={"aws_account_id": account_id, "execute_auto": True, "async_dispatch": False},
        )
        assert eval_resp.status_code == 200
        outcomes = {item["action_type"]: item for item in eval_resp.json()}
        assert outcomes["delete_volume"]["outcome"] == "auto_remediate"
        assert outcomes["release_eip"]["outcome"] == "needs_approval"

        # Volume is now deleted in AWS and snapshot backup exists
        assert ec2.describe_volumes()["Volumes"] == []
        vol_job_id = outcomes["delete_volume"]["remediation_job_id"]
        vol_job = client.get(f"/api/v1/remediations/{vol_job_id}", headers=headers).json()
        assert vol_job["status"] == "succeeded"
        assert vol_job["backup_ref"]["snapshot_id"].startswith("snap-")

        # 6. Rollback volume from snapshot
        rb_resp = client.post(f"/api/v1/remediations/{vol_job_id}/rollback", headers=headers)
        assert rb_resp.status_code == 200
        assert rb_resp.json()["status"] == "rolled_back"
        assert len(ec2.describe_volumes()["Volumes"]) == 1
        assert ec2.describe_volumes()["Volumes"][0]["VolumeId"] != vol_id

        # 7. Approve EIP remediation asynchronously and process via RemediationWorker
        eip_job_id = outcomes["release_eip"]["remediation_job_id"]
        app_resp = client.post(
            f"/api/v1/remediations/{eip_job_id}/approve",
            headers=headers,
            json={"reason": "Confirmed unused EIP", "async_mode": True},
        )
        assert app_resp.status_code == 200
        assert app_resp.json()["status"] == "queued"

        session_factory = sessionmaker(bind=db_session.get_bind(), expire_on_commit=False)
        worker = RemediationWorker(
            sqs=sqs_service,
            runner=RemediationRunnerService(
                kms=KmsEncryptionService(
                    kms_client=aws_mocks["kms"], key_id="alias/costguard-data-key"
                ),
                sts=AwsStsService(sts_client=aws_mocks["sts"]),
            ),
            session_factory=session_factory,
        )
        assert worker.poll_once(wait_time_seconds=0) == 1
        assert ec2.describe_addresses()["Addresses"] == []

        eip_job_done = client.get(f"/api/v1/remediations/{eip_job_id}", headers=headers).json()
        assert eip_job_done["status"] == "succeeded"
        assert eip_job_done["result_details"]["released_allocation_id"] == eip_alloc

        # Unsupported rollback returns 422
        assert (
            client.post(f"/api/v1/remediations/{eip_job_id}/rollback", headers=headers).status_code
            == 422
        )

        # 8. Verify immutable audit trail covers policies, execution, approval, and rollback
        audit = client.get("/api/v1/audit-logs", headers=headers, params={"limit": 100}).json()
        audit_actions = {item["action"] for item in audit["items"]}
        assert "policy.created" in audit_actions
        assert "policy.evaluated" in audit_actions
        assert "remediation.succeeded" in audit_actions
        assert "remediation.rolled_back" in audit_actions
        assert "remediation.approved" in audit_actions

        # Finding status for EIP is remediated
        eip_updated = client.get(f"/api/v1/findings/{eip_finding['id']}", headers=headers).json()
        assert eip_updated["status"] == "remediated"
