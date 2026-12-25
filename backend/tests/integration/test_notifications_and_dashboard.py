import json
from unittest.mock import MagicMock

import boto3
from fastapi.testclient import TestClient

from app.api.deps import get_notification_service
from app.main import app
from app.services.kms import KmsEncryptionService
from app.services.notifications import NotificationService


def test_notifications_slack_email_and_dashboard_overview(
    client: TestClient,
    db_session,
    aws_mocks: dict[str, object],
) -> None:
    import uuid

    from app.models.organization import PlanTier
    from app.services.entitlements import require_test_org_plan
    slack_post = MagicMock()
    slack_resp = MagicMock()
    slack_resp.raise_for_status.return_value = None
    slack_post.return_value = slack_resp

    ses_mock = MagicMock()
    kms_svc = KmsEncryptionService(kms_client=aws_mocks["kms"], key_id="alias/costguard-data-key")
    notif_svc = NotificationService(kms=kms_svc, ses_client=ses_mock, http_post=slack_post)
    app.dependency_overrides[get_notification_service] = lambda: notif_svc

    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "alerts@org.io",
            "password": "StrongPassword123!",
            "full_name": "Alerts Owner",
            "organization_name": "Alerts Org",
        },
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    org_id = uuid.UUID(client.get("/api/v1/auth/me", headers=headers).json()["org_id"])
    require_test_org_plan(db_session, org_id, PlanTier.GROWTH)
    db_session.commit()

    # Create Slack & Email notification channels
    slack_ch = client.post(
        "/api/v1/notifications",
        headers=headers,
        json={
            "name": "FinOps Slack",
            "channel_type": "slack",
            "target": "https://hooks.slack.com/services/T000/B000/SECRET123456",
        },
    )
    assert slack_ch.status_code == 201
    assert "SECRET123456" not in slack_ch.json()["target_preview"]

    email_ch = client.post(
        "/api/v1/notifications",
        headers=headers,
        json={
            "name": "FinOps Email",
            "channel_type": "email",
            "target": "finops@org.io",
        },
    )
    assert email_ch.status_code == 201

    # Test-ping Slack channel
    assert (
        client.post(
            f"/api/v1/notifications/{slack_ch.json()['id']}/test", headers=headers
        ).status_code
        == 200
    )
    assert slack_post.call_count == 1

    # Connect AWS account and run scan -> sends scan_summary to Slack & SES
    init = client.post(
        "/api/v1/accounts/onboarding",
        headers=headers,
        json={"name": "Prod AWS", "enable_remediation": True},
    )
    acct_id = init.json()["account_id"]
    ext_id = init.json()["external_id"]
    role = aws_mocks["iam"].create_role(
        RoleName="AlertScanRole",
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
        json={"role_arn": role["Role"]["Arn"], "remediation_role_arn": role["Role"]["Arn"]},
    )

    ec2 = boto3.client("ec2", region_name="us-east-1")
    ec2.allocate_address(Domain="vpc")

    scan_resp = client.post(
        "/api/v1/scans",
        headers=headers,
        json={"aws_account_id": acct_id, "regions": ["us-east-1"]},
    )
    assert scan_resp.status_code == 201
    assert slack_post.call_count == 2
    assert ses_mock.send_email.call_count == 1

    # Set policy to APPROVAL and evaluate -> sends approval_request with approve link
    client.put("/api/v1/policies/release_eip", headers=headers, json={"mode": "approval"})
    eval_resp = client.post(
        "/api/v1/remediations/evaluate",
        headers=headers,
        json={"aws_account_id": acct_id},
    )
    assert eval_resp.status_code == 200
    assert slack_post.call_count == 3
    assert "approve=" in json.dumps(slack_post.call_args_list[-1].kwargs["json"])

    # Dashboard overview endpoint
    overview = client.get("/api/v1/dashboard/overview", headers=headers)
    assert overview.status_code == 200
    ov = overview.json()
    assert float(ov["total_monthly_waste_usd"]) == 3.65
    assert ov["open_findings_count"] == 1
    assert ov["pending_approvals_count"] == 1
    assert ov["connected_accounts_count"] == 1
    assert len(ov["trends"]) == 1
    assert len(ov["by_account"]) == 1
