import json

import boto3
from fastapi.testclient import TestClient


def _register_and_connect(
    client: TestClient, aws_mocks: dict[str, object], email: str, org_name: str
) -> tuple[dict[str, str], str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Org Owner",
            "organization_name": org_name,
        },
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    init = client.post(
        "/api/v1/accounts/onboarding",
        headers=headers,
        json={"name": "Attribution AWS", "enable_remediation": False},
    )
    assert init.status_code == 201
    acct_id = init.json()["account_id"]
    ext_id = init.json()["external_id"]

    role = aws_mocks["iam"].create_role(
        RoleName=f"CostGuardAttr-{acct_id[:8]}",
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
        f"/api/v1/accounts/{acct_id}/connect",
        headers=headers,
        json={"role_arn": role["Role"]["Arn"]},
    )
    assert conn.status_code == 200
    assert conn.json()["status"] == "connected"
    return headers, acct_id


def test_attribution_owners_api_mappings_settings_and_rbac(
    client: TestClient, db_session, aws_mocks: dict[str, object]
) -> None:
    import uuid

    from app.models.organization import PlanTier
    from app.services.entitlements import require_test_org_plan

    headers, acct_id = _register_and_connect(
        client, aws_mocks, "attr-owner@costguard.io", "Attr API Org"
    )
    org_id = uuid.UUID(client.get("/api/v1/auth/me", headers=headers).json()["org_id"])
    require_test_org_plan(db_session, org_id, PlanTier.TEAM)
    db_session.commit()

    # Create tagged resources across owners + one untagged EIP
    ec2 = boto3.client("ec2", region_name="us-east-1")
    ec2.run_instances(
        ImageId="ami-12345678",
        MinCount=1,
        MaxCount=1,
        InstanceType="t3.micro",
        TagSpecifications=[
            {"ResourceType": "instance", "Tags": [{"Key": "Owner", "Value": "alice-cli"}]}
        ],
    )
    ec2.create_volume(
        AvailabilityZone="us-east-1a",
        Size=20,
        VolumeType="gp3",
        TagSpecifications=[
            {"ResourceType": "volume", "Tags": [{"Key": "CreatedBy", "Value": "bob"}]}
        ],
    )
    ec2.allocate_address(Domain="vpc")

    # Seed scan findings so waste attribution joins cleanly
    scan = client.post(
        "/api/v1/scans",
        headers=headers,
        json={"aws_account_id": acct_id, "regions": ["us-east-1"]},
    )
    assert scan.status_code == 201

    # Configure owner mapping (alice-cli -> Alice Chen) & attribution settings
    map_resp = client.post(
        f"/api/v1/accounts/{acct_id}/owner-mappings",
        headers=headers,
        json={"raw_identity": "alice-cli", "display_name": "Alice Chen", "team": "Core"},
    )
    assert map_resp.status_code == 201
    mapping_id = map_resp.json()["id"]

    # Duplicate raw_identity rejected with 409
    dup = client.post(
        f"/api/v1/accounts/{acct_id}/owner-mappings",
        headers=headers,
        json={"raw_identity": "alice-cli", "display_name": "Duplicate"},
    )
    assert dup.status_code == 409

    upd_map = client.put(
        f"/api/v1/accounts/{acct_id}/owner-mappings/{mapping_id}",
        headers=headers,
        json={"display_name": "Alice Chen", "team": "Platform"},
    )
    assert upd_map.status_code == 200
    assert upd_map.json()["team"] == "Platform"

    settings_resp = client.put(
        f"/api/v1/accounts/{acct_id}/attribution/settings",
        headers=headers,
        json={
            "tag_keys": ["Owner", "CreatedBy", "Team", "aws:createdBy"],
            "cloudtrail_enabled": True,
            "athena_enabled": False,
            "cost_explorer_enabled": False,
            "retention_days": 180,
        },
    )
    assert settings_resp.status_code == 200
    assert settings_resp.json()["retention_days"] == 180

    # Refresh attribution
    refresh = client.post(
        f"/api/v1/accounts/{acct_id}/attribution/refresh",
        headers=headers,
        json={"regions": ["us-east-1"]},
    )
    assert refresh.status_code == 200
    assert refresh.json()["resources_inventoried"] >= 4

    # List owners
    owners_resp = client.get(f"/api/v1/accounts/{acct_id}/owners", headers=headers)
    assert owners_resp.status_code == 200
    owners_data = owners_resp.json()
    by_owner = {item["owner"]: item for item in owners_data["items"]}
    assert "Alice Chen" in by_owner
    assert "bob" in by_owner
    assert "Unattributed" in by_owner
    assert float(by_owner["bob"]["waste_monthly_cost_usd"]) > 0
    assert len(by_owner["Alice Chen"]["trend"]) == 1

    # Drill-down resources for Alice Chen and Unattributed
    alice_res = client.get(
        f"/api/v1/accounts/{acct_id}/owners/Alice%20Chen/resources", headers=headers
    )
    assert alice_res.status_code == 200
    assert alice_res.json()["total"] >= 1
    assert alice_res.json()["items"][0]["confidence"] == "high"

    unattr_res = client.get(
        f"/api/v1/accounts/{acct_id}/owners/Unattributed/resources", headers=headers
    )
    assert unattr_res.status_code == 200
    assert unattr_res.json()["total"] >= 1
    assert len(unattr_res.json()["items"][0]["findings"]) >= 1

    # Summary endpoint
    summary = client.get(f"/api/v1/accounts/{acct_id}/attribution/summary", headers=headers)
    assert summary.status_code == 200
    assert summary.json()["total_resources"] >= 4
    assert summary.json()["attributed_resources"] >= 2
    assert summary.json()["unattributed_resources"] >= 1

    # RBAC: viewer can read owners & summary, but cannot mutate settings or mappings
    viewer_create = client.post(
        "/api/v1/users",
        headers=headers,
        json={
            "email": "viewer-attr@costguard.io",
            "password": "ViewerPassword123!",
            "full_name": "Viewer",
            "role": "viewer",
        },
    )
    assert viewer_create.status_code == 201
    viewer_login = client.post(
        "/api/v1/auth/login",
        json={"email": "viewer-attr@costguard.io", "password": "ViewerPassword123!"},
    )
    v_headers = {"Authorization": f"Bearer {viewer_login.json()['access_token']}"}

    assert client.get(f"/api/v1/accounts/{acct_id}/owners", headers=v_headers).status_code == 200
    assert (
        client.post(
            f"/api/v1/accounts/{acct_id}/attribution/refresh",
            headers=v_headers,
            json={"regions": ["us-east-1"]},
        ).status_code
        == 403
    )
    assert (
        client.delete(
            f"/api/v1/accounts/{acct_id}/owner-mappings/{mapping_id}",
            headers=v_headers,
        ).status_code
        == 403
    )

    # Tenant isolation: another org gets 404
    other_headers, _ = _register_and_connect(
        client, aws_mocks, "other-attr@costguard.io", "Other Org"
    )
    assert (
        client.get(f"/api/v1/accounts/{acct_id}/owners", headers=other_headers).status_code == 404
    )

    # Owner deletes mapping cleanly
    assert (
        client.delete(
            f"/api/v1/accounts/{acct_id}/owner-mappings/{mapping_id}",
            headers=headers,
        ).status_code
        == 204
    )
