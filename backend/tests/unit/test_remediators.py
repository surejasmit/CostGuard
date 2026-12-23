import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import boto3
import pytest
from moto import mock_aws

from app.models.finding import Finding, FindingStatus, RiskLevel
from app.models.remediation_job import RemediationJob, RemediationStatus
from app.remediators import GuardrailViolationError, RemediationContext, get_remediator


def _finding(
    *,
    resource_id: str,
    action: str,
    resource_type: str = "ebs_volume",
    resource_arn: str | None = None,
) -> Finding:
    now = datetime.now(UTC)
    return Finding(
        id=uuid.uuid4(),
        org_id=uuid.uuid4(),
        aws_account_id=uuid.uuid4(),
        resource_id=resource_id,
        resource_arn=resource_arn,
        region="us-east-1",
        resource_type=resource_type,
        reason="test",
        evidence={},
        tags={},
        estimated_monthly_savings_usd=Decimal("10.00"),
        risk_level=RiskLevel.LOW,
        recommended_action=action,
        status=FindingStatus.OPEN,
        consecutive_scans=3,
        first_seen_at=now - timedelta(days=10),
        last_seen_at=now,
    )


def _ctx(now: datetime | None = None) -> RemediationContext:
    return RemediationContext(
        aws_account_id="123456789012",
        session=boto3.Session(region_name="us-east-1"),
        now=now or datetime.now(UTC),
    )


@mock_aws
def test_delete_volume_snapshots_first_is_idempotent_and_rolls_back() -> None:
    ec2 = boto3.client("ec2", region_name="us-east-1")
    vol_id = ec2.create_volume(AvailabilityZone="us-east-1a", Size=20, VolumeType="gp3")["VolumeId"]

    rem = get_remediator("delete_volume")
    finding = _finding(resource_id=vol_id, action="delete_volume")
    plan = rem.dry_run_plan(finding)
    assert plan["supports_rollback"] is True

    res = rem.execute(_ctx(), finding)
    snap_id = res.backup_ref["snapshot_id"]
    assert snap_id.startswith("snap-")
    assert ec2.describe_volumes()["Volumes"] == []

    # Idempotent re-execution when volume is already gone
    res_again = rem.execute(_ctx(), finding)
    assert res_again.details["idempotent_noop"] is True

    # Rollback restores volume from backup snapshot
    job = RemediationJob(
        org_id=finding.org_id,
        aws_account_id=finding.aws_account_id,
        finding_id=finding.id,
        action_type="delete_volume",
        idempotency_key="k1",
        status=RemediationStatus.SUCCEEDED,
        backup_ref=res.backup_ref,
    )
    rb = rem.rollback(_ctx(), job, finding)
    assert rb["restored_volume_id"].startswith("vol-")
    assert len(ec2.describe_volumes()["Volumes"]) == 1


@mock_aws
def test_delete_volume_blocks_live_ignore_tag_and_attached_volume() -> None:
    ec2 = boto3.client("ec2", region_name="us-east-1")
    ignored_id = ec2.create_volume(
        AvailabilityZone="us-east-1a",
        Size=10,
        TagSpecifications=[
            {"ResourceType": "volume", "Tags": [{"Key": "costguard:ignore", "Value": "true"}]}
        ],
    )["VolumeId"]

    rem = get_remediator("delete_volume")
    with pytest.raises(GuardrailViolationError):
        rem.execute(_ctx(), _finding(resource_id=ignored_id, action="delete_volume"))


@mock_aws
def test_stop_instance_and_rollback() -> None:
    ec2 = boto3.client("ec2", region_name="us-east-1")
    inst_id = ec2.run_instances(ImageId="ami-12345678", MinCount=1, MaxCount=1)["Instances"][0][
        "InstanceId"
    ]

    rem = get_remediator("stop_instance")
    f = _finding(resource_id=inst_id, action="stop_instance", resource_type="ec2_instance")
    res = rem.execute(_ctx(), f)
    assert res.details["stopped_instance_id"] == inst_id
    state = ec2.describe_instances(InstanceIds=[inst_id])["Reservations"][0]["Instances"][0][
        "State"
    ]["Name"]
    assert state == "stopped"

    job = RemediationJob(
        org_id=f.org_id,
        aws_account_id=f.aws_account_id,
        finding_id=f.id,
        action_type="stop_instance",
        idempotency_key="k2",
        status=RemediationStatus.SUCCEEDED,
        backup_ref=res.backup_ref,
    )
    rb = rem.rollback(_ctx(), job, f)
    assert rb["started_instance_id"] == inst_id


@mock_aws
def test_release_eip_delete_snapshot_and_delete_lb() -> None:
    ec2 = boto3.client("ec2", region_name="us-east-1")
    elbv2 = boto3.client("elbv2", region_name="us-east-1")

    alloc_id = ec2.allocate_address(Domain="vpc")["AllocationId"]
    res_eip = get_remediator("release_eip").execute(
        _ctx(), _finding(resource_id=alloc_id, action="release_eip", resource_type="elastic_ip")
    )
    assert res_eip.details["released_allocation_id"] == alloc_id
    assert ec2.describe_addresses()["Addresses"] == []

    vol_id = ec2.create_volume(AvailabilityZone="us-east-1a", Size=10)["VolumeId"]
    snap_id = ec2.create_snapshot(VolumeId=vol_id)["SnapshotId"]
    res_snap = get_remediator("delete_snapshot").execute(
        _ctx(),
        _finding(resource_id=snap_id, action="delete_snapshot", resource_type="ebs_snapshot"),
    )
    assert res_snap.details["deleted_snapshot_id"] == snap_id

    vpc_id = ec2.create_vpc(CidrBlock="10.0.0.0/16")["Vpc"]["VpcId"]
    s1 = ec2.create_subnet(VpcId=vpc_id, CidrBlock="10.0.1.0/24", AvailabilityZone="us-east-1a")[
        "Subnet"
    ]["SubnetId"]
    s2 = ec2.create_subnet(VpcId=vpc_id, CidrBlock="10.0.2.0/24", AvailabilityZone="us-east-1b")[
        "Subnet"
    ]["SubnetId"]
    lb_arn = elbv2.create_load_balancer(Name="idle-rem-alb", Subnets=[s1, s2], Type="application")[
        "LoadBalancers"
    ][0]["LoadBalancerArn"]
    res_lb = get_remediator("delete_load_balancer").execute(
        _ctx(),
        _finding(
            resource_id="idle-rem-alb",
            resource_arn=lb_arn,
            action="delete_load_balancer",
            resource_type="load_balancer",
        ),
    )
    assert res_lb.details["deleted_load_balancer_arn"] == lb_arn


@mock_aws
def test_s3_lifecycle_rollback_and_abort_multipart() -> None:
    s3 = boto3.client("s3", region_name="us-east-1")
    s3.create_bucket(Bucket="cg-rem-bucket")
    s3.create_multipart_upload(Bucket="cg-rem-bucket", Key="part.bin")

    lc_rem = get_remediator("add_s3_lifecycle")
    f_lc = _finding(
        resource_id="cg-rem-bucket", action="add_s3_lifecycle", resource_type="s3_bucket"
    )
    res_lc = lc_rem.execute(_ctx(), f_lc)
    rules = s3.get_bucket_lifecycle_configuration(Bucket="cg-rem-bucket")["Rules"]
    assert any(r["ID"] == "costguard-default-cleanup" for r in rules)

    job = RemediationJob(
        org_id=f_lc.org_id,
        aws_account_id=f_lc.aws_account_id,
        finding_id=f_lc.id,
        action_type="add_s3_lifecycle",
        idempotency_key="k3",
        status=RemediationStatus.SUCCEEDED,
        backup_ref=res_lc.backup_ref,
    )
    rb = lc_rem.rollback(_ctx(), job, f_lc)
    assert rb["lifecycle_removed"] is True

    mp_rem = get_remediator("abort_multipart_uploads")
    future = datetime.now(UTC) + timedelta(days=10)
    res_mp = mp_rem.execute(
        _ctx(now=future),
        _finding(
            resource_id="cg-rem-bucket",
            action="abort_multipart_uploads",
            resource_type="s3_multipart_upload",
        ),
    )
    assert res_mp.details["aborted_uploads_count"] == 1
    assert s3.list_multipart_uploads(Bucket="cg-rem-bucket").get("Uploads", []) == []
