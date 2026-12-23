from datetime import UTC, datetime, timedelta
from decimal import Decimal

import boto3
from moto import mock_aws

from app.models.finding import RiskLevel
from app.scanners.base import ScanContext
from app.scanners.load_balancers import IdleLoadBalancersScanner
from app.scanners.nat_gateways import LowTrafficNatGatewaysScanner
from app.scanners.rds_underutilized import UnderutilizedRdsScanner
from app.scanners.registry import run_scanners_parallel
from app.scanners.s3_waste import S3WasteScanner
from app.scanners.stopped_resources import StoppedEc2BillingScanner
from app.scanners.untagged_resources import UntaggedResourcesScanner
from app.services.pricing import PricingService


def _make_ctx(now: datetime | None = None) -> ScanContext:
    return ScanContext(
        aws_account_id="123456789012",
        session=boto3.Session(region_name="us-east-1"),
        pricing=PricingService(enable_remote_api=False),
        now=now or datetime.now(UTC),
    )


@mock_aws
def test_idle_load_balancers_scanner() -> None:
    ec2 = boto3.client("ec2", region_name="us-east-1")
    elbv2 = boto3.client("elbv2", region_name="us-east-1")
    cw = boto3.client("cloudwatch", region_name="us-east-1")

    vpc_id = ec2.create_vpc(CidrBlock="10.0.0.0/16")["Vpc"]["VpcId"]
    s1 = ec2.create_subnet(VpcId=vpc_id, CidrBlock="10.0.1.0/24", AvailabilityZone="us-east-1a")[
        "Subnet"
    ]["SubnetId"]
    s2 = ec2.create_subnet(VpcId=vpc_id, CidrBlock="10.0.2.0/24", AvailabilityZone="us-east-1b")[
        "Subnet"
    ]["SubnetId"]

    idle_alb = elbv2.create_load_balancer(Name="idle-alb", Subnets=[s1, s2], Type="application")[
        "LoadBalancers"
    ][0]
    active_alb = elbv2.create_load_balancer(
        Name="active-alb", Subnets=[s1, s2], Type="application"
    )["LoadBalancers"][0]

    tg = elbv2.create_target_group(Name="active-tg", Protocol="HTTP", Port=80, VpcId=vpc_id)[
        "TargetGroups"
    ][0]
    elbv2.create_listener(
        LoadBalancerArn=active_alb["LoadBalancerArn"],
        Protocol="HTTP",
        Port=80,
        DefaultActions=[{"Type": "forward", "TargetGroupArn": tg["TargetGroupArn"]}],
    )
    inst_id = ec2.run_instances(ImageId="ami-12345678", MinCount=1, MaxCount=1)["Instances"][0][
        "InstanceId"
    ]
    elbv2.register_targets(TargetGroupArn=tg["TargetGroupArn"], Targets=[{"Id": inst_id}])

    now = datetime.now(UTC)
    active_dim = active_alb["LoadBalancerArn"].split(":loadbalancer/", 1)[-1]
    idle_dim = idle_alb["LoadBalancerArn"].split(":loadbalancer/", 1)[-1]
    cw.put_metric_data(
        Namespace="AWS/ApplicationELB",
        MetricData=[
            {
                "MetricName": "RequestCount",
                "Dimensions": [{"Name": "LoadBalancer", "Value": active_dim}],
                "Timestamp": now - timedelta(days=1),
                "Value": 2500.0,
            },
            {
                "MetricName": "RequestCount",
                "Dimensions": [{"Name": "LoadBalancer", "Value": idle_dim}],
                "Timestamp": now - timedelta(days=1),
                "Value": 0.0,
            },
        ],
    )

    findings = IdleLoadBalancersScanner().scan_region(_make_ctx(now=now), "us-east-1")
    assert len(findings) == 1
    assert findings[0].resource_id == "idle-alb"
    assert findings[0].resource_type == "load_balancer"
    assert findings[0].recommended_action == "delete_load_balancer"
    assert findings[0].estimated_monthly_savings_usd == Decimal("16.43")


@mock_aws
def test_underutilized_and_stopped_rds_scanner() -> None:
    rds = boto3.client("rds", region_name="us-east-1")
    cw = boto3.client("cloudwatch", region_name="us-east-1")

    rds.create_db_instance(
        DBInstanceIdentifier="idle-db",
        DBInstanceClass="db.t3.medium",
        Engine="postgres",
        AllocatedStorage=50,
    )
    rds.create_db_instance(
        DBInstanceIdentifier="stopped-db",
        DBInstanceClass="db.t3.small",
        Engine="postgres",
        AllocatedStorage=100,
    )
    rds.stop_db_instance(DBInstanceIdentifier="stopped-db")

    now = datetime.now(UTC)
    cw.put_metric_data(
        Namespace="AWS/RDS",
        MetricData=[
            {
                "MetricName": "CPUUtilization",
                "Dimensions": [{"Name": "DBInstanceIdentifier", "Value": "idle-db"}],
                "Timestamp": now - timedelta(days=1),
                "Value": 1.5,
            },
            {
                "MetricName": "DatabaseConnections",
                "Dimensions": [{"Name": "DBInstanceIdentifier", "Value": "idle-db"}],
                "Timestamp": now - timedelta(days=1),
                "Value": 0.0,
            },
        ],
    )

    findings = UnderutilizedRdsScanner().scan_region(_make_ctx(now=now), "us-east-1")
    by_id = {f.resource_id: f for f in findings}
    assert "idle-db" in by_id
    assert by_id["idle-db"].recommended_action == "downsize_or_stop_rds"
    assert by_id["idle-db"].risk_level == RiskLevel.HIGH

    assert "stopped-db" in by_id
    assert by_id["stopped-db"].recommended_action == "snapshot_and_delete_rds"
    assert by_id["stopped-db"].estimated_monthly_savings_usd == Decimal("10.00")


@mock_aws
def test_stopped_ec2_billing_scanner() -> None:
    ec2 = boto3.client("ec2", region_name="us-east-1")
    inst_id = ec2.run_instances(
        ImageId="ami-12345678",
        InstanceType="t3.micro",
        MinCount=1,
        MaxCount=1,
        BlockDeviceMappings=[
            {"DeviceName": "/dev/xvda", "Ebs": {"VolumeSize": 40, "VolumeType": "gp3"}}
        ],
    )["Instances"][0]["InstanceId"]
    ec2.stop_instances(InstanceIds=[inst_id])

    future = datetime.now(UTC) + timedelta(days=35)
    findings = StoppedEc2BillingScanner().scan_region(_make_ctx(now=future), "us-east-1")
    assert len(findings) == 1
    assert findings[0].resource_id == inst_id
    assert findings[0].resource_type == "stopped_ec2_ebs"
    assert findings[0].estimated_monthly_savings_usd == Decimal("3.20")


@mock_aws
def test_s3_waste_scanner_and_global_dedup() -> None:
    s3 = boto3.client("s3", region_name="us-east-1")
    s3.create_bucket(Bucket="cg-no-lifecycle")
    s3.create_multipart_upload(Bucket="cg-no-lifecycle", Key="large-file.bin")

    s3.create_bucket(Bucket="cg-has-lifecycle")
    s3.put_bucket_lifecycle_configuration(
        Bucket="cg-has-lifecycle",
        LifecycleConfiguration={
            "Rules": [
                {
                    "ID": "expire-old",
                    "Status": "Enabled",
                    "Filter": {"Prefix": ""},
                    "Expiration": {"Days": 90},
                }
            ]
        },
    )

    future = datetime.now(UTC) + timedelta(days=10)
    findings, _, _ = run_scanners_parallel(
        _make_ctx(now=future),
        scanners=[S3WasteScanner()],
        regions=["us-east-1", "us-west-2"],
    )
    types_by_bucket = {(f.resource_id, f.resource_type) for f in findings}
    assert ("cg-no-lifecycle", "s3_bucket") in types_by_bucket
    assert ("cg-no-lifecycle", "s3_multipart_upload") in types_by_bucket
    assert ("cg-has-lifecycle", "s3_bucket") not in types_by_bucket
    # Global scanner runs once, not duplicated per region
    assert len(findings) == 2


@mock_aws
def test_low_traffic_nat_gateways_scanner() -> None:
    ec2 = boto3.client("ec2", region_name="us-east-1")
    cw = boto3.client("cloudwatch", region_name="us-east-1")

    vpc_id = ec2.create_vpc(CidrBlock="10.1.0.0/16")["Vpc"]["VpcId"]
    subnet_id = ec2.create_subnet(
        VpcId=vpc_id, CidrBlock="10.1.1.0/24", AvailabilityZone="us-east-1a"
    )["Subnet"]["SubnetId"]
    alloc_id = ec2.allocate_address(Domain="vpc")["AllocationId"]
    nat_id = ec2.create_nat_gateway(SubnetId=subnet_id, AllocationId=alloc_id)["NatGateway"][
        "NatGatewayId"
    ]

    now = datetime.now(UTC)
    cw.put_metric_data(
        Namespace="AWS/NATGateway",
        MetricData=[
            {
                "MetricName": "BytesInFromSource",
                "Dimensions": [{"Name": "NatGatewayId", "Value": nat_id}],
                "Timestamp": now - timedelta(days=2),
                "Value": 2048.0,
            }
        ],
    )

    findings = LowTrafficNatGatewaysScanner().scan_region(_make_ctx(now=now), "us-east-1")
    assert len(findings) == 1
    assert findings[0].resource_id == nat_id
    assert findings[0].resource_type == "nat_gateway"
    assert findings[0].estimated_monthly_savings_usd == Decimal("32.85")


@mock_aws
def test_untagged_resources_scanner() -> None:
    ec2 = boto3.client("ec2", region_name="us-east-1")
    ec2.create_volume(
        AvailabilityZone="us-east-1a",
        Size=10,
        VolumeType="gp3",
        TagSpecifications=[
            {
                "ResourceType": "volume",
                "Tags": [
                    {"Key": "Owner", "Value": "finops"},
                    {"Key": "Environment", "Value": "prod"},
                ],
            }
        ],
    )
    untagged_vol = ec2.create_volume(AvailabilityZone="us-east-1a", Size=10, VolumeType="gp3")

    findings = UntaggedResourcesScanner().scan_region(_make_ctx(), "us-east-1")
    assert len(findings) == 1
    assert findings[0].resource_id == untagged_vol["VolumeId"]
    assert findings[0].resource_type == "untagged_resource"
    assert set(findings[0].evidence["missing_tags"]) == {"owner", "environment"}
