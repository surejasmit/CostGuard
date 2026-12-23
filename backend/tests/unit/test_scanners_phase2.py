from datetime import UTC, datetime, timedelta
from decimal import Decimal
from unittest.mock import MagicMock

import boto3
from botocore.exceptions import ClientError
from moto import mock_aws

from app.models.finding import RiskLevel
from app.scanners.base import BaseScanner, ScanContext, with_backoff
from app.scanners.ebs_volumes import UnattachedEbsVolumesScanner
from app.scanners.ec2_idle import IdleEc2InstancesScanner
from app.scanners.elastic_ips import UnassociatedElasticIpsScanner
from app.scanners.registry import run_scanners_parallel
from app.scanners.snapshots_amis import SnapshotsAndAmisScanner
from app.services.pricing import PricingService


def _make_ctx(now: datetime | None = None) -> ScanContext:
    return ScanContext(
        aws_account_id="123456789012",
        session=boto3.Session(region_name="us-east-1"),
        pricing=PricingService(enable_remote_api=False),
        now=now or datetime.now(UTC),
    )


def test_with_backoff_retries_on_throttling() -> None:
    fn = MagicMock(
        side_effect=[
            ClientError({"Error": {"Code": "Throttling", "Message": "Rate exceeded"}}, "Op"),
            "ok",
        ]
    )
    assert with_backoff(fn, base_delay=0.001) == "ok"
    assert fn.call_count == 2


@mock_aws
def test_unattached_ebs_volumes_scanner() -> None:
    ec2 = boto3.client("ec2", region_name="us-east-1")
    unattached = ec2.create_volume(
        AvailabilityZone="us-east-1a",
        Size=100,
        VolumeType="gp3",
        TagSpecifications=[{"ResourceType": "volume", "Tags": [{"Key": "env", "Value": "dev"}]}],
    )
    attached = ec2.create_volume(AvailabilityZone="us-east-1a", Size=50, VolumeType="gp2")
    inst = ec2.run_instances(ImageId="ami-12345678", MinCount=1, MaxCount=1)["Instances"][0]
    ec2.attach_volume(
        VolumeId=attached["VolumeId"],
        InstanceId=inst["InstanceId"],
        Device="/dev/sdf",
    )

    findings = UnattachedEbsVolumesScanner().scan_region(_make_ctx(), "us-east-1")
    assert len(findings) == 1
    f = findings[0]
    assert f.resource_id == unattached["VolumeId"]
    assert f.resource_type == "ebs_volume"
    assert f.estimated_monthly_savings_usd == Decimal("8.00")
    assert f.risk_level == RiskLevel.LOW
    assert f.recommended_action == "delete_volume"
    assert f.tags == {"env": "dev"}


@mock_aws
def test_idle_ec2_instances_scanner() -> None:
    ec2 = boto3.client("ec2", region_name="us-east-1")
    cw = boto3.client("cloudwatch", region_name="us-east-1")

    idle_id = ec2.run_instances(
        ImageId="ami-12345678",
        InstanceType="t3.large",
        MinCount=1,
        MaxCount=1,
    )["Instances"][0]["InstanceId"]
    busy_id = ec2.run_instances(
        ImageId="ami-12345678",
        InstanceType="t3.large",
        MinCount=1,
        MaxCount=1,
    )["Instances"][0]["InstanceId"]

    now = datetime.now(UTC)
    for days_ago in range(1, 5):
        ts = now - timedelta(days=days_ago)
        cw.put_metric_data(
            Namespace="AWS/EC2",
            MetricData=[
                {
                    "MetricName": "CPUUtilization",
                    "Dimensions": [{"Name": "InstanceId", "Value": idle_id}],
                    "Timestamp": ts,
                    "Value": 1.2,
                },
                {
                    "MetricName": "NetworkIn",
                    "Dimensions": [{"Name": "InstanceId", "Value": idle_id}],
                    "Timestamp": ts,
                    "Value": 100_000.0,
                },
                {
                    "MetricName": "CPUUtilization",
                    "Dimensions": [{"Name": "InstanceId", "Value": busy_id}],
                    "Timestamp": ts,
                    "Value": 48.0,
                },
            ],
        )

    findings = IdleEc2InstancesScanner().scan_region(_make_ctx(now=now), "us-east-1")
    assert len(findings) == 1
    f = findings[0]
    assert f.resource_id == idle_id
    assert f.resource_type == "ec2_instance"
    assert f.risk_level == RiskLevel.MEDIUM
    assert f.recommended_action == "stop_instance"
    assert f.evidence["rightsize_suggestion"] == "t3.medium"
    assert f.estimated_monthly_savings_usd == Decimal("60.74")


@mock_aws
def test_unassociated_elastic_ips_scanner() -> None:
    ec2 = boto3.client("ec2", region_name="us-east-1")
    unassoc = ec2.allocate_address(Domain="vpc")
    assoc = ec2.allocate_address(Domain="vpc")
    inst_id = ec2.run_instances(ImageId="ami-12345678", MinCount=1, MaxCount=1)["Instances"][0][
        "InstanceId"
    ]
    ec2.associate_address(AllocationId=assoc["AllocationId"], InstanceId=inst_id)

    findings = UnassociatedElasticIpsScanner().scan_region(_make_ctx(), "us-east-1")
    assert len(findings) == 1
    assert findings[0].resource_id == unassoc["AllocationId"]
    assert findings[0].resource_type == "elastic_ip"
    assert findings[0].estimated_monthly_savings_usd == Decimal("3.65")
    assert findings[0].recommended_action == "release_eip"


@mock_aws
def test_snapshots_and_amis_scanner() -> None:
    ec2 = boto3.client("ec2", region_name="us-east-1")

    # Volume kept alive -> old snapshot not tied to AMI should be flagged as old
    vol = ec2.create_volume(AvailabilityZone="us-east-1a", Size=40, VolumeType="gp3")
    old_snap = ec2.create_snapshot(VolumeId=vol["VolumeId"], Description="old backup")

    # Orphaned snapshot whose source volume is deleted
    orphan_vol = ec2.create_volume(AvailabilityZone="us-east-1a", Size=20, VolumeType="gp3")
    orphan_snap = ec2.create_snapshot(VolumeId=orphan_vol["VolumeId"], Description="orphan")
    ec2.delete_volume(VolumeId=orphan_vol["VolumeId"])

    # Unused AMI created from an instance (and later unused)
    inst_id = ec2.run_instances(ImageId="ami-12345678", MinCount=1, MaxCount=1)["Instances"][0][
        "InstanceId"
    ]
    unused_ami = ec2.create_image(InstanceId=inst_id, Name="unused-legacy-ami")
    ec2.terminate_instances(InstanceIds=[inst_id])

    future_now = datetime.now(UTC) + timedelta(days=95)
    findings = SnapshotsAndAmisScanner().scan_region(_make_ctx(now=future_now), "us-east-1")

    by_id = {f.resource_id: f for f in findings}
    assert old_snap["SnapshotId"] in by_id
    assert by_id[old_snap["SnapshotId"]].resource_type == "ebs_snapshot"
    assert by_id[old_snap["SnapshotId"]].estimated_monthly_savings_usd == Decimal("2.00")

    assert orphan_snap["SnapshotId"] in by_id
    assert by_id[orphan_snap["SnapshotId"]].evidence["orphaned"] is True

    assert unused_ami["ImageId"] in by_id
    assert by_id[unused_ami["ImageId"]].resource_type == "ami"
    assert by_id[unused_ami["ImageId"]].recommended_action == "deregister_ami"


@mock_aws
def test_run_scanners_parallel_isolates_region_errors() -> None:
    ec2_east = boto3.client("ec2", region_name="us-east-1")
    ec2_east.create_volume(AvailabilityZone="us-east-1a", Size=50, VolumeType="gp3")

    class FailingInWestScanner(BaseScanner):
        name = "failing_west"
        resource_types = ("test",)

        def scan_region(self, ctx: ScanContext, region: str):
            if region == "us-west-2":
                raise ClientError(
                    {"Error": {"Code": "UnauthorizedOperation", "Message": "Denied"}},
                    "DescribeTest",
                )
            return []

    findings, regions, errors = run_scanners_parallel(
        _make_ctx(),
        scanners=[UnattachedEbsVolumesScanner(), FailingInWestScanner()],
        regions=["us-east-1", "us-west-2"],
    )
    assert len(findings) == 1
    assert findings[0].region == "us-east-1"
    assert sorted(regions) == ["us-east-1", "us-west-2"]
    assert "us-west-2" in errors
    assert "us-east-1" not in errors
