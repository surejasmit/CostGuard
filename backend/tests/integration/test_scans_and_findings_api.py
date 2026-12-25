import json

import boto3
from fastapi.testclient import TestClient


def _setup_connected_account(
    client: TestClient,
    aws_mocks: dict[str, object],
    email: str = "owner@scan.io",
    org: str = "Scan Org",
) -> tuple[dict[str, str], str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Scan Owner",
            "organization_name": org,
        },
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    init = client.post(
        "/api/v1/accounts/onboarding",
        headers=headers,
        json={"name": "Primary AWS"},
    )
    assert init.status_code == 201
    account_id = init.json()["account_id"]
    external_id = init.json()["external_id"]

    role = aws_mocks["iam"].create_role(
        RoleName=f"CostGuardScanRole-{account_id[:8]}",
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
    )

    conn = client.post(
        f"/api/v1/accounts/{account_id}/connect",
        headers=headers,
        json={"role_arn": role["Role"]["Arn"]},
    )
    assert conn.status_code == 200
    assert conn.json()["status"] == "connected"
    return headers, account_id


def test_scan_lifecycle_findings_summary_and_resolution(
    client: TestClient,
    aws_mocks: dict[str, object],
) -> None:
    headers, account_id = _setup_connected_account(client, aws_mocks)

    # Create wasteful resources in us-east-1 (tagged so UntaggedResourcesScanner skips vol)
    ec2 = boto3.client("ec2", region_name="us-east-1")
    vol = ec2.create_volume(
        AvailabilityZone="us-east-1a",
        Size=100,
        VolumeType="gp3",
        TagSpecifications=[
            {
                "ResourceType": "volume",
                "Tags": [
                    {"Key": "owner", "Value": "platform"},
                    {"Key": "environment", "Value": "dev"},
                ],
            }
        ],
    )
    ec2.allocate_address(Domain="vpc")

    # 1st Scan
    scan1 = client.post(
        "/api/v1/scans",
        headers=headers,
        json={"aws_account_id": account_id, "regions": ["us-east-1"]},
    )
    assert scan1.status_code == 201, scan1.text
    s1_data = scan1.json()
    assert s1_data["status"] == "completed"
    assert s1_data["findings_count"] == 2
    assert float(s1_data["total_monthly_savings_usd"]) == 11.65  # 8.00 EBS + 3.65 EIP

    # 2nd Scan -> consecutive_scans increments to 2
    scan2 = client.post(
        "/api/v1/scans",
        headers=headers,
        json={"aws_account_id": account_id, "regions": ["us-east-1"]},
    )
    assert scan2.status_code == 201

    findings_resp = client.get(
        "/api/v1/findings",
        headers=headers,
        params={"status": "open", "sort_by": "savings_desc"},
    )
    assert findings_resp.status_code == 200
    f_data = findings_resp.json()
    assert f_data["total"] == 2
    assert float(f_data["total_monthly_savings_usd"]) == 11.65
    assert f_data["items"][0]["resource_type"] == "ebs_volume"
    assert f_data["items"][0]["consecutive_scans"] == 2

    # Summary endpoint
    summary = client.get("/api/v1/findings/summary", headers=headers)
    assert summary.status_code == 200
    sum_data = summary.json()
    assert sum_data["total_open_findings"] == 2
    assert float(sum_data["total_monthly_waste_usd"]) == 11.65
    assert len(sum_data["by_resource_type"]) == 2

    # Delete the EBS volume in AWS and re-scan -> volume finding becomes 'resolved'
    ec2.delete_volume(VolumeId=vol["VolumeId"])
    scan3 = client.post(
        "/api/v1/scans",
        headers=headers,
        json={"aws_account_id": account_id, "regions": ["us-east-1"]},
    )
    assert scan3.status_code == 201
    assert scan3.json()["findings_count"] == 1

    resolved = client.get(
        "/api/v1/findings",
        headers=headers,
        params={"status": "resolved"},
    )
    assert resolved.status_code == 200
    assert resolved.json()["total"] == 1
    assert resolved.json()["items"][0]["resource_id"] == vol["VolumeId"]

    # Ignore remaining finding
    eip_finding_id = client.get(
        "/api/v1/findings",
        headers=headers,
        params={"status": "open"},
    ).json()["items"][0]["id"]
    patch_resp = client.patch(
        f"/api/v1/findings/{eip_finding_id}/status",
        headers=headers,
        json={"status": "ignored"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["status"] == "ignored"

    # Scan history endpoints
    scans_list = client.get("/api/v1/scans", headers=headers)
    assert scans_list.status_code == 200
    assert len(scans_list.json()) == 3
    assert client.get(f"/api/v1/scans/{s1_data['id']}", headers=headers).status_code == 200


def test_findings_rbac_and_tenant_isolation(
    client: TestClient,
    db_session,
    aws_mocks: dict[str, object],
) -> None:
    import uuid

    from app.models.organization import PlanTier
    from app.services.entitlements import require_test_org_plan

    owner_headers, account_id = _setup_connected_account(
        client, aws_mocks, email="owner@tenant-a.io", org="Tenant A"
    )
    org_id = uuid.UUID(client.get("/api/v1/auth/me", headers=owner_headers).json()["org_id"])
    require_test_org_plan(db_session, org_id, PlanTier.TEAM)
    db_session.commit()
    ec2 = boto3.client("ec2", region_name="us-east-1")
    ec2.allocate_address(Domain="vpc")

    client.post(
        "/api/v1/scans",
        headers=owner_headers,
        json={"aws_account_id": account_id, "regions": ["us-east-1"]},
    )
    finding_id = client.get("/api/v1/findings", headers=owner_headers).json()["items"][0]["id"]

    # Viewer in Tenant A can read findings, cannot trigger scans or ignore findings
    client.post(
        "/api/v1/users",
        headers=owner_headers,
        json={
            "email": "viewer@tenant-a.io",
            "password": "ViewerPassword123!",
            "full_name": "Viewer",
            "role": "viewer",
        },
    )
    v_token = client.post(
        "/api/v1/auth/login",
        json={"email": "viewer@tenant-a.io", "password": "ViewerPassword123!"},
    ).json()["access_token"]
    v_headers = {"Authorization": f"Bearer {v_token}"}

    assert client.get("/api/v1/findings", headers=v_headers).status_code == 200
    assert (
        client.post(
            "/api/v1/scans",
            headers=v_headers,
            json={"aws_account_id": account_id, "regions": ["us-east-1"]},
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/findings/{finding_id}/status",
            headers=v_headers,
            json={"status": "ignored"},
        ).status_code
        == 403
    )

    # Tenant B cannot see Tenant A's findings
    b_headers, _ = _setup_connected_account(
        client, aws_mocks, email="owner@tenant-b.io", org="Tenant B"
    )
    assert client.get(f"/api/v1/findings/{finding_id}", headers=b_headers).status_code == 404
    assert client.get("/api/v1/findings", headers=b_headers).json()["total"] == 0


def test_bulk_status_and_idempotency_key(
    client: TestClient,
    aws_mocks: dict[str, object],
) -> None:
    headers, account_id = _setup_connected_account(
        client, aws_mocks, email="bulk@scan.io", org="Bulk Org"
    )
    ec2 = boto3.client("ec2", region_name="us-east-1")
    ec2.allocate_address(Domain="vpc")
    ec2.allocate_address(Domain="vpc")

    scan_headers = {**headers, "X-Idempotency-Key": "scan-idem-1"}
    scan_a = client.post(
        "/api/v1/scans",
        headers=scan_headers,
        json={"aws_account_id": account_id, "regions": ["us-east-1"]},
    )
    scan_b = client.post(
        "/api/v1/scans",
        headers=scan_headers,
        json={"aws_account_id": account_id, "regions": ["us-east-1"]},
    )
    assert scan_a.status_code == 201
    assert scan_b.status_code == 201
    assert scan_a.json()["id"] == scan_b.json()["id"]

    items = client.get("/api/v1/findings", headers=headers).json()["items"]
    ids = [item["id"] for item in items]
    assert len(ids) >= 2

    bulk_resp = client.patch(
        "/api/v1/findings/bulk-status",
        headers={**headers, "X-Idempotency-Key": "bulk-idem-1"},
        json={"finding_ids": ids, "status": "ignored"},
    )
    assert bulk_resp.status_code == 200, bulk_resp.text
    assert bulk_resp.json()["updated_count"] == len(ids)
    assert bulk_resp.json()["status"] == "ignored"

    # Replaying the exact same idempotency key returns the cached response
    bulk_replay = client.patch(
        "/api/v1/findings/bulk-status",
        headers={**headers, "X-Idempotency-Key": "bulk-idem-1"},
        json={"finding_ids": ids, "status": "open"},
    )
    assert bulk_replay.status_code == 200
    assert bulk_replay.json()["status"] == "ignored"
