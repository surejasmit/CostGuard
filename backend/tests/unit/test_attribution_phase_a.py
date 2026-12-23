import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import boto3
from moto import mock_aws
from sqlalchemy.orm import Session

from app.models.attribution import (
    AttributionConfidence,
    AttributionMethod,
    OwnerCostDaily,
    OwnerMapping,
    OwnerType,
    ResourceAttribution,
)
from app.models.aws_account import AccountStatus, AWSAccount
from app.models.finding import Finding, FindingStatus, RiskLevel
from app.models.organization import Organization
from app.scanners.base import ScanContext
from app.services.attribution import (
    UNATTRIBUTED_OWNER,
    CostAttributionService,
    collect_region_inventory,
    parse_created_by_identity,
    resolve_owner_from_tags,
)
from app.services.aws_sts import AwsStsService
from app.services.kms import KmsEncryptionService
from app.services.pricing import PricingService


def test_parse_created_by_identity_variants() -> None:
    assert parse_created_by_identity("alice") == ("alice", OwnerType.IAM_USER)
    assert parse_created_by_identity("IAMUser:AIDA12345:bob") == ("bob", OwnerType.IAM_USER)
    assert parse_created_by_identity("AssumedRole:AROA12345:deploy-bot") == (
        "AROA12345/deploy-bot",
        OwnerType.ASSUMED_ROLE,
    )
    assert parse_created_by_identity("Root:631865398827") == ("root", OwnerType.ROOT)
    assert parse_created_by_identity("AWSService:autoscaling.amazonaws.com") == (
        "autoscaling.amazonaws.com",
        OwnerType.SERVICE,
    )


def test_resolve_owner_from_tags_priority_aliases_and_fallback() -> None:
    acct_id = uuid.uuid4()
    org_id = uuid.uuid4()
    mappings = {
        "alice-cli": OwnerMapping(
            org_id=org_id,
            account_id=acct_id,
            raw_identity="alice-cli",
            display_name="Alice Chen",
            team="Platform",
        )
    }

    # Priority order: Owner wins over Team; both captured in evidence
    res = resolve_owner_from_tags(
        {"team": "Data", "owner": "alice-cli", "CreatedBy": "bob"},
        tag_keys=["Owner", "CreatedBy", "Team"],
        mappings=mappings,
    )
    assert res.owner == "Alice Chen"
    assert res.owner_type == OwnerType.IAM_USER
    assert res.method == AttributionMethod.TAG
    assert res.confidence == AttributionConfidence.HIGH
    assert res.evidence_json["tag_key"] == "owner"
    assert res.evidence_json["mapped_from"] == "alice-cli"
    assert res.evidence_json["team"] == "Platform"
    assert set(res.evidence_json["all_matching_tags"].keys()) == {"owner", "CreatedBy", "team"}

    # Empty/whitespace tag skipped; falls back to next configured key
    res2 = resolve_owner_from_tags(
        {"Owner": "   ", "aws:createdBy": "IAMUser:AIDAX:carol"},
        tag_keys=["Owner", "aws:createdBy"],
    )
    assert res2.owner == "carol"
    assert res2.evidence_json["tag_key"] == "aws:createdBy"

    # Fallback to Unattributed
    res3 = resolve_owner_from_tags(
        {"Name": "temp-box"},
        tag_keys=["Owner", "Team"],
    )
    assert res3.owner == UNATTRIBUTED_OWNER
    assert res3.owner_type == OwnerType.UNKNOWN
    assert res3.method == AttributionMethod.NONE
    assert res3.confidence == AttributionConfidence.NONE
    assert res3.evidence_json["reason"] == "no_owner_tag"


def test_pricing_rds_total_monthly_cost_variants() -> None:
    pricing = PricingService(enable_remote_api=False)
    running_single = pricing.estimate_rds_total_monthly_cost(
        "us-east-1", "db.t3.micro", allocated_storage_gb=20, storage_type="gp2"
    )
    stopped_single = pricing.estimate_rds_total_monthly_cost(
        "us-east-1",
        "db.t3.micro",
        allocated_storage_gb=20,
        storage_type="gp2",
        status="stopped",
    )
    multi_az = pricing.estimate_rds_total_monthly_cost(
        "us-east-1", "db.t3.micro", allocated_storage_gb=20, storage_type="gp2", multi_az=True
    )
    assert running_single == Decimal("14.41")  # 0.017*730 (12.41) + 20*0.10 (2.00)
    assert stopped_single == Decimal("2.00")
    assert multi_az == Decimal("28.82")


@mock_aws
def test_collect_region_inventory_and_attribution_refresh(
    db_session: Session, aws_mocks: dict[str, object]
) -> None:
    ec2 = boto3.client("ec2", region_name="us-east-1")
    ec2.run_instances(
        ImageId="ami-12345678",
        MinCount=1,
        MaxCount=1,
        InstanceType="t3.micro",
        TagSpecifications=[
            {"ResourceType": "instance", "Tags": [{"Key": "Owner", "Value": "alice"}]}
        ],
    )
    vol = ec2.create_volume(
        AvailabilityZone="us-east-1a",
        Size=10,
        VolumeType="gp3",
        TagSpecifications=[
            {"ResourceType": "volume", "Tags": [{"Key": "CreatedBy", "Value": "bob"}]}
        ],
    )
    ec2.create_snapshot(
        VolumeId=vol["VolumeId"],
        Description="untagged-snap",
    )
    eip = ec2.allocate_address(Domain="vpc")

    pricing = PricingService(enable_remote_api=False)
    ctx = ScanContext(
        aws_account_id="123456789012",
        session=boto3.Session(region_name="us-east-1"),
        pricing=pricing,
        now=datetime.now(UTC),
    )
    inventory = collect_region_inventory(ctx, "us-east-1")
    by_type = {r.resource_type: r for r in inventory}
    assert "ec2_instance" in by_type
    assert by_type["ec2_instance"].estimated_monthly_cost_usd > Decimal("0.00")
    assert by_type["ebs_volume"].estimated_monthly_cost_usd == Decimal("0.80")
    assert by_type["elastic_ip"].resource_id == eip["AllocationId"]
    assert by_type["elastic_ip"].estimated_monthly_cost_usd == Decimal("3.65")

    # End-to-end CostAttributionService.refresh_account_attribution
    org = Organization(name="Attr Org")
    db_session.add(org)
    db_session.flush()

    role = aws_mocks["iam"].create_role(
        RoleName="AttrScanRole",
        AssumeRolePolicyDocument=(
            '{"Version":"2012-10-17","Statement":[{"Effect":"Allow",'
            '"Principal":{"AWS":"arn:aws:iam::123456789012:root"},'
            '"Action":"sts:AssumeRole"}]}'
        ),
    )
    kms = KmsEncryptionService(kms_client=aws_mocks["kms"], key_id="alias/costguard-data-key")
    account = AWSAccount(
        id=uuid.uuid4(),
        org_id=org.id,
        name="Attr Account",
        aws_account_id="123456789012",
        status=AccountStatus.CONNECTED,
        external_id_encrypted="placeholder",
    )
    db_session.add(account)
    db_session.flush()
    enc_ctx = {"org_id": str(org.id), "account_id": str(account.id)}
    account.external_id_encrypted = kms.encrypt("ext-attr-1", context=enc_ctx)
    account.role_arn_encrypted = kms.encrypt(role["Role"]["Arn"], context=enc_ctx)

    # Seed an open finding for bob's unattached volume
    db_session.add(
        Finding(
            org_id=org.id,
            aws_account_id=account.id,
            resource_id=vol["VolumeId"],
            region="us-east-1",
            resource_type="ebs_volume",
            reason="Unattached volume",
            estimated_monthly_savings_usd=Decimal("0.80"),
            risk_level=RiskLevel.LOW,
            recommended_action="delete_volume",
            status=FindingStatus.OPEN,
        )
    )
    db_session.commit()

    service = CostAttributionService(
        kms=kms,
        sts=AwsStsService(sts_client=aws_mocks["sts"]),
        pricing=pricing,
    )
    t1 = datetime.now(UTC)
    summary1 = service.refresh_account_attribution(
        db_session, account=account, actor_user_id=None, regions=["us-east-1"], now=t1
    )
    assert summary1["resources_inventoried"] >= 4

    bob_vol = (
        db_session.query(ResourceAttribution)
        .filter_by(account_id=account.id, resource_id=vol["VolumeId"])
        .one()
    )
    assert bob_vol.owner == "bob"
    assert bob_vol.waste_monthly_cost_usd == Decimal("0.80")
    assert bob_vol.method == AttributionMethod.TAG
    assert bob_vol.confidence == AttributionConfidence.HIGH

    # Second refresh after deleting EIP removes decommissioned resource and preserves first_seen
    ec2.release_address(AllocationId=eip["AllocationId"])
    t2 = t1 + timedelta(hours=1)
    service.refresh_account_attribution(
        db_session, account=account, actor_user_id=None, regions=["us-east-1"], now=t2
    )
    db_session.refresh(bob_vol)
    assert bob_vol.first_seen.replace(tzinfo=None) == t1.replace(tzinfo=None)
    assert bob_vol.last_verified.replace(tzinfo=None) == t2.replace(tzinfo=None)
    assert (
        db_session.query(ResourceAttribution)
        .filter_by(account_id=account.id, resource_id=eip["AllocationId"])
        .first()
        is None
    )
    daily_bob = (
        db_session.query(OwnerCostDaily)
        .filter_by(account_id=account.id, owner="bob", date=t2.date())
        .one()
    )
    assert daily_bob.waste_cost == Decimal("0.80")
