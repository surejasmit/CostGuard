import json
from unittest.mock import MagicMock

from botocore.exceptions import ClientError
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_sts_service
from app.main import app
from app.models.audit_log import AuditLog
from app.models.aws_account import AWSAccount
from app.services.aws_sts import AwsStsService


def _auth_headers(client: TestClient, email: str, org: str) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Test Owner",
            "organization_name": org,
        },
    )
    assert resp.status_code == 201
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _create_iam_role(iam_client, role_name: str, external_id: str) -> str:
    trust_policy = {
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
    res = iam_client.create_role(
        RoleName=role_name,
        AssumeRolePolicyDocument=json.dumps(trust_policy),
    )
    return res["Role"]["Arn"]


def test_account_onboarding_connect_verify_and_audit(
    client: TestClient,
    db_session: Session,
    aws_mocks: dict[str, object],
) -> None:
    headers = _auth_headers(client, "ops@alpha.io", "Alpha Org")

    # Step 1: Initiate onboarding
    init_resp = client.post(
        "/api/v1/accounts/onboarding",
        headers=headers,
        json={"name": "Alpha Production", "enable_remediation": True},
    )
    assert init_resp.status_code == 201, init_resp.text
    init_data = init_resp.json()
    account_id = init_data["account_id"]
    external_id = init_data["external_id"]
    assert external_id.startswith("cg-ext-")
    assert init_data["status"] == "pending"
    assert "param_ExternalId=" in init_data["launch_stack_url"]

    # Resuming onboarding for pending account returns same ExternalId
    resume_resp = client.get(f"/api/v1/accounts/{account_id}/onboarding", headers=headers)
    assert resume_resp.status_code == 200, resume_resp.text
    resume_data = resume_resp.json()
    assert resume_data["external_id"] == external_id
    assert resume_data["account_id"] == account_id

    # Ensure ExternalId and RoleARN are stored KMS-encrypted, never plaintext
    import uuid

    db_acct = db_session.get(AWSAccount, uuid.UUID(account_id))
    assert db_acct is not None
    assert external_id not in db_acct.external_id_encrypted

    # Step 2: Provision IAM roles in moto and connect account
    scan_role_arn = _create_iam_role(aws_mocks["iam"], "CostGuardScanRole", external_id)
    rem_role_arn = _create_iam_role(aws_mocks["iam"], "CostGuardRemediationRole", external_id)

    connect_resp = client.post(
        f"/api/v1/accounts/{account_id}/connect",
        headers=headers,
        json={
            "role_arn": scan_role_arn,
            "remediation_role_arn": rem_role_arn,
        },
    )
    assert connect_resp.status_code == 200, connect_resp.text
    connect_data = connect_resp.json()
    assert connect_data["status"] == "connected"
    assert connect_data["aws_account_id"] == "123456789012"
    assert connect_data["remediation_verified"] is True
    assert connect_data["error_message"] is None

    # Step 3: List & get accounts (External ID is never exposed in list/get)
    list_resp = client.get("/api/v1/accounts", headers=headers)
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1
    assert "external_id" not in list_resp.json()[0]
    assert list_resp.json()[0]["has_remediation_role"] is True

    # Step 4: Re-verify endpoint
    verify_resp = client.post(f"/api/v1/accounts/{account_id}/verify", headers=headers)
    assert verify_resp.status_code == 200
    assert verify_resp.json()["status"] == "connected"

    # Step 5: Tenant isolation - Beta Org cannot view or delete Alpha's account
    beta_headers = _auth_headers(client, "ops@beta.io", "Beta Org")
    assert client.get(f"/api/v1/accounts/{account_id}", headers=beta_headers).status_code == 404
    assert client.delete(f"/api/v1/accounts/{account_id}", headers=beta_headers).status_code == 404

    # Step 6: Verify audit trail recorded onboarding + connect + verify
    actions = [
        row.action
        for row in db_session.scalars(select(AuditLog).order_by(AuditLog.created_at)).all()
    ]
    assert "account.onboarding_initiated" in actions
    assert "account.connect" in actions
    assert "account.verify" in actions


def test_account_connect_rejects_mismatched_account_ids(client: TestClient) -> None:
    headers = _auth_headers(client, "ops@gamma.io", "Gamma Org")
    init_resp = client.post(
        "/api/v1/accounts/onboarding",
        headers=headers,
        json={"name": "Gamma Sandbox"},
    )
    account_id = init_resp.json()["account_id"]

    resp = client.post(
        f"/api/v1/accounts/{account_id}/connect",
        headers=headers,
        json={
            "role_arn": "arn:aws:iam::111111111111:role/CostGuardScanRole",
            "remediation_role_arn": "arn:aws:iam::222222222222:role/CostGuardRemediationRole",
        },
    )
    assert resp.status_code == 422


def test_account_connect_surfaces_clear_sts_error_on_external_id_mismatch(
    client: TestClient,
) -> None:
    headers = _auth_headers(client, "ops@delta.io", "Delta Org")
    init_resp = client.post(
        "/api/v1/accounts/onboarding",
        headers=headers,
        json={"name": "Delta Prod"},
    )
    account_id = init_resp.json()["account_id"]

    failing_sts = MagicMock()
    failing_sts.assume_role.side_effect = ClientError(
        error_response={
            "Error": {
                "Code": "AccessDenied",
                "Message": "Not authorized to perform sts:AssumeRole with ExternalId",
            }
        },
        operation_name="AssumeRole",
    )
    app.dependency_overrides[get_sts_service] = lambda: AwsStsService(sts_client=failing_sts)

    resp = client.post(
        f"/api/v1/accounts/{account_id}/connect",
        headers=headers,
        json={"role_arn": "arn:aws:iam::123456789012:role/CostGuardScanRole"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "error"
    assert "ExternalId mismatch" in data["error_message"]


def test_attach_remediation_role_on_connected_account_and_preflight_guard(
    client: TestClient,
    db_session: Session,
    aws_mocks: dict[str, object],
) -> None:
    import uuid
    from decimal import Decimal

    from app.models.finding import Finding, RiskLevel
    from app.models.organization import PlanTier
    from app.services.entitlements import require_test_org_plan

    headers = _auth_headers(client, "attach-rem@epsilon.io", "Epsilon Org")
    init_resp = client.post(
        "/api/v1/accounts/onboarding",
        headers=headers,
        json={"name": "Epsilon Sandbox", "enable_remediation": False},
    )
    assert init_resp.status_code == 201
    account_id = init_resp.json()["account_id"]
    ext_id = init_resp.json()["external_id"]

    scan_arn = _create_iam_role(aws_mocks["iam"], "EpsilonScanRole", ext_id)
    conn = client.post(
        f"/api/v1/accounts/{account_id}/connect",
        headers=headers,
        json={"role_arn": scan_arn},
    )
    assert conn.status_code == 200
    assert conn.json()["status"] == "connected"

    # Seed an open finding on this read-only account and confirm preflight 422
    acct_uuid = uuid.UUID(account_id)
    acct_row = db_session.get(AWSAccount, acct_uuid)
    assert acct_row is not None
    finding = Finding(
        org_id=acct_row.org_id,
        aws_account_id=acct_uuid,
        resource_id="eipalloc-123456",
        region="us-east-1",
        resource_type="elastic_ip",
        reason="Unassociated EIP",
        estimated_monthly_savings_usd=Decimal("3.65"),
        risk_level=RiskLevel.LOW,
        recommended_action="release_eip",
    )
    db_session.add(finding)
    require_test_org_plan(db_session, acct_row.org_id, PlanTier.GROWTH)
    db_session.commit()

    preflight = client.post(
        f"/api/v1/remediations/findings/{finding.id}/request",
        headers=headers,
    )
    assert preflight.status_code == 422
    assert "CostGuardRemediationRole" in preflight.json()["detail"]

    # Fetch remediation setup for existing account
    setup = client.get(f"/api/v1/accounts/{account_id}/remediation-setup", headers=headers)
    assert setup.status_code == 200
    assert setup.json()["external_id"] == ext_id
    assert "param_EnableRemediationRole=true" in setup.json()["launch_stack_url"]

    # Reject mismatched AWS account ID cleanly without breaking ScanRole connection
    mismatch = client.patch(
        f"/api/v1/accounts/{account_id}/remediation-role",
        headers=headers,
        json={"remediation_role_arn": "arn:aws:iam::999999999999:role/CostGuardRemediationRole"},
    )
    assert mismatch.status_code == 422

    # Create valid remediation role in moto and attach it
    rem_arn = _create_iam_role(aws_mocks["iam"], "EpsilonRemRole", ext_id)
    attach = client.patch(
        f"/api/v1/accounts/{account_id}/remediation-role",
        headers=headers,
        json={"remediation_role_arn": rem_arn},
    )
    assert attach.status_code == 200, attach.text
    assert attach.json()["remediation_verified"] is True

    accts = client.get("/api/v1/accounts", headers=headers).json()
    assert accts[0]["has_remediation_role"] is True

    # Request remediation now succeeds cleanly
    req_ok = client.post(
        f"/api/v1/remediations/findings/{finding.id}/request",
        headers=headers,
    )
    assert req_ok.status_code == 201
