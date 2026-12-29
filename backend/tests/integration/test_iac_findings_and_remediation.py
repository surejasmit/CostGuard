import json
import uuid
from unittest.mock import patch

import boto3
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.attribution import AttributionMethod, OwnerType
from app.models.organization import PlanTier
from app.services.entitlements import require_test_org_plan


def _setup_account(
    client: TestClient,
    aws_mocks: dict[str, object],
    *,
    email: str,
    enable_remediation: bool = True,
) -> tuple[dict[str, str], str, str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Infra Owner",
            "organization_name": f"Org-{email}",
        },
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    org_id = client.get("/api/v1/auth/me", headers=headers).json()["org_id"]

    init = client.post(
        "/api/v1/accounts/onboarding",
        headers=headers,
        json={"name": "Primary AWS", "enable_remediation": enable_remediation},
    )
    account_id = init.json()["account_id"]
    ext_id = init.json()["external_id"]

    def _mk_role(name: str) -> str:
        return aws_mocks["iam"].create_role(
            RoleName=name,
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
        )["Role"]["Arn"]

    scan_arn = _mk_role(f"CGScan-{account_id[:8]}")
    rem_arn = _mk_role(f"CGRem-{account_id[:8]}") if enable_remediation else None

    conn = client.post(
        f"/api/v1/accounts/{account_id}/connect",
        headers=headers,
        json={"role_arn": scan_arn, "remediation_role_arn": rem_arn},
    )
    assert conn.status_code == 200
    return headers, org_id, account_id


def test_starter_and_growth_detect_iac_block_delete_and_resolve_on_rescan(
    client: TestClient,
    db_session: Session,
    aws_mocks: dict[str, object],
) -> None:
    # Works on Starter plan out of the box (no upgrade required for IaC detection)
    headers, org_id, account_id = _setup_account(
        client, aws_mocks, email="iac-starter@cloudora.io", enable_remediation=True
    )

    ec2 = boto3.client("ec2", region_name="us-east-1")
    # 1. Untagged EBS volume created by Terraform (detected via CloudTrail userAgent)
    tf_untagged_vol = ec2.create_volume(AvailabilityZone="us-east-1a", Size=40, VolumeType="gp3")[
        "VolumeId"
    ]
    # 2. Tagged Terraform EBS volume
    tf_tagged_vol = ec2.create_volume(
        AvailabilityZone="us-east-1a",
        Size=25,
        VolumeType="gp3",
        TagSpecifications=[
            {
                "ResourceType": "volume",
                "Tags": [
                    {"Key": "ManagedBy", "Value": "terraform"},
                    {"Key": "owner", "Value": "platform"},
                    {"Key": "environment", "Value": "prod"},
                ],
            }
        ],
    )["VolumeId"]
    # 3. Unmanaged leftover volume (safe for direct cleanup)
    manual_vol = ec2.create_volume(
        AvailabilityZone="us-east-1a",
        Size=10,
        VolumeType="gp3",
        TagSpecifications=[
            {
                "ResourceType": "volume",
                "Tags": [
                    {"Key": "owner", "Value": "sandbox"},
                    {"Key": "environment", "Value": "dev"},
                ],
            }
        ],
    )["VolumeId"]

    def _fake_ct_lookup(self, scan_ctx, **kwargs):
        if kwargs["resource_id"] == tf_untagged_vol:
            return (
                "dev-user-12",
                OwnerType.IAM_USER,
                AttributionMethod.CLOUDTRAIL,
                "medium",
                {
                    "source": "cloudtrail",
                    "iac": {
                        "managed": True,
                        "provider": "terraform",
                        "source": "cloudtrail_user_agent",
                        "owner": "dev-user-12",
                    },
                },
            )
        return ("Unattributed", OwnerType.UNKNOWN, AttributionMethod.NONE, "none", {})

    with patch(
        "app.services.cloudtrail_attribution.CloudTrailAttributionLookup.lookup_creation_owner",
        new=_fake_ct_lookup,
    ):
        scan_resp = client.post(
            "/api/v1/scans",
            headers=headers,
            json={"aws_account_id": account_id, "regions": ["us-east-1"]},
        )
        assert scan_resp.status_code == 201

    findings = client.get("/api/v1/findings?status=open&limit=50", headers=headers).json()["items"]
    by_res = {f["resource_id"]: f for f in findings if f["resource_type"] == "ebs_volume"}

    assert by_res[tf_untagged_vol]["iac_managed"] is True
    assert by_res[tf_untagged_vol]["iac_provider"] == "terraform"
    assert by_res[tf_untagged_vol]["iac_source"] == "cloudtrail_user_agent"
    assert by_res[tf_untagged_vol]["iac_details"]["owner"] == "dev-user-12"

    assert by_res[tf_tagged_vol]["iac_managed"] is True
    assert by_res[tf_tagged_vol]["iac_provider"] == "terraform"
    assert by_res[tf_tagged_vol]["iac_source"] == "tag"

    assert by_res[manual_vol]["iac_managed"] is False

    # Even after upgrading to Growth, direct deletion of Terraform resources is locked (409 Conflict)
    require_test_org_plan(db_session, uuid.UUID(org_id), PlanTier.GROWTH)
    db_session.commit()

    dry = client.post(
        "/api/v1/remediations/dry-run",
        headers=headers,
        json={"finding_id": by_res[tf_untagged_vol]["id"]},
    )
    assert dry.status_code == 200
    assert dry.json()["execution_plan"]["blocked_by_iac"] is True
    assert "terraform apply" in dry.json()["policy_decision"]["reason"]

    req_tf = client.post(
        f"/api/v1/remediations/findings/{by_res[tf_untagged_vol]['id']}/request",
        headers=headers,
    )
    assert req_tf.status_code == 409
    assert "Terraform" in req_tf.json()["detail"]

    # Meanwhile unmanaged manual waste still queues & executes cleanly
    req_manual = client.post(
        f"/api/v1/remediations/findings/{by_res[manual_vol]['id']}/request",
        headers=headers,
    )
    assert req_manual.status_code == 201

    # Simulate removing tf_untagged_vol via Terraform (`terraform apply`) and re-scanning -> resolved!
    ec2.delete_volume(VolumeId=tf_untagged_vol)
    with patch(
        "app.services.cloudtrail_attribution.CloudTrailAttributionLookup.lookup_creation_owner",
        new=_fake_ct_lookup,
    ):
        scan2 = client.post(
            "/api/v1/scans",
            headers=headers,
            json={"aws_account_id": account_id, "regions": ["us-east-1"]},
        )
        assert scan2.status_code == 201

    resolved = client.get("/api/v1/findings?status=resolved&limit=50", headers=headers).json()[
        "items"
    ]
    assert any(f["resource_id"] == tf_untagged_vol for f in resolved)
    open_after = client.get("/api/v1/findings?status=open&limit=50", headers=headers).json()[
        "items"
    ]
    assert any(f["resource_id"] == tf_tagged_vol for f in open_after)
