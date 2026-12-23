"""Provision 4 temporary IAM users launching distinct free-tier-friendly AWS waste resources.

Each user's ephemeral access key is kept strictly in memory only long enough to execute the
create calls (generating real CloudTrail userIdentity records), then immediately deleted before
this script exits. Zero access keys or passwords are ever saved to disk.
"""

from __future__ import annotations

import argparse
import json
import secrets
import string
import time
from pathlib import Path
from typing import Any

import boto3
from botocore.exceptions import ClientError

MANIFEST_PATH = Path(__file__).with_name("manifest.json")
TEST_USERS = ("cg-attr-alice", "cg-attr-bob", "cg-attr-carol", "cg-attr-dave")
IAM_PATH = "/costguard-test/"
SANDBOX_POLICY = json.dumps(
    {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Action": [
                    "ec2:RunInstances",
                    "ec2:StopInstances",
                    "ec2:CreateVolume",
                    "ec2:CreateSnapshot",
                    "ec2:AllocateAddress",
                    "ec2:CreateTags",
                    "ec2:DescribeImages",
                    "ec2:DescribeAvailabilityZones",
                    "s3:CreateBucket",
                ],
                "Resource": "*",
            }
        ],
    }
)


def _with_iam_propagation_retry(fn, *args, **kwargs):
    for attempt in range(6):
        try:
            return fn(*args, **kwargs)
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            if (
                code in {"AuthFailure", "InvalidClientTokenId", "SignatureDoesNotMatch"}
                and attempt < 5
            ):
                time.sleep(3 + attempt * 2)
                continue
            raise


def _latest_al2023_ami(ec2_client: Any) -> str:
    resp = ec2_client.describe_images(
        Owners=["amazon"],
        Filters=[
            {"Name": "name", "Values": ["al2023-ami-2023*-x86_64"]},
            {"Name": "state", "Values": ["available"]},
        ],
    )
    images = sorted(resp.get("Images", []), key=lambda i: i.get("CreationDate", ""), reverse=True)
    if not images:
        raise RuntimeError("Could not find an Amazon Linux 2023 AMI in target region")
    return str(images[0]["ImageId"])


def _user_session(iam_client: Any, username: str, region: str) -> tuple[boto3.Session, str]:
    key = iam_client.create_access_key(UserName=username)["AccessKey"]
    key_id = key["AccessKeyId"]
    # Wait briefly for IAM access key propagation across AWS endpoints
    time.sleep(10)
    session = boto3.Session(
        aws_access_key_id=key_id,
        aws_secret_access_key=key["SecretAccessKey"],
        region_name=region,
    )
    return session, key_id


def setup_environment(region: str, profile: str | None) -> dict[str, Any]:
    admin_session = (
        boto3.Session(profile_name=profile, region_name=region)
        if profile
        else boto3.Session(region_name=region)
    )
    iam = admin_session.client("iam")
    ec2_admin = admin_session.client("ec2")

    az = ec2_admin.describe_availability_zones()["AvailabilityZones"][0]["ZoneName"]
    ami_id = _latest_al2023_ami(ec2_admin)
    alphabet = string.ascii_lowercase + string.digits
    suffix = "".join(secrets.choice(alphabet) for _ in range(6))

    manifest: dict[str, Any] = {
        "region": region,
        "users": list(TEST_USERS),
        "instances": [],
        "volumes": [],
        "snapshots": [],
        "allocation_ids": [],
        "buckets": [],
    }

    for uname in TEST_USERS:
        try:
            iam.create_user(Path=IAM_PATH, UserName=uname)
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") != "EntityAlreadyExists":
                raise
        iam.put_user_policy(
            UserName=uname,
            PolicyName="CostGuardTestSandbox",
            PolicyDocument=SANDBOX_POLICY,
        )

    # 1. Alice: tagged Owner=cg-attr-alice (t2.micro stopped + 8 GiB gp3 volume)
    s_alice, k_alice = _user_session(iam, "cg-attr-alice", region)
    try:
        ec2 = s_alice.client("ec2")
        run = _with_iam_propagation_retry(
            ec2.run_instances,
            ImageId=ami_id,
            MinCount=1,
            MaxCount=1,
            InstanceType="t2.micro",
            TagSpecifications=[
                {
                    "ResourceType": "instance",
                    "Tags": [{"Key": "Owner", "Value": "cg-attr-alice"}],
                }
            ],
        )
        inst_id = run["Instances"][0]["InstanceId"]
        manifest["instances"].append(inst_id)
        _with_iam_propagation_retry(ec2.stop_instances, InstanceIds=[inst_id])

        vol = _with_iam_propagation_retry(
            ec2.create_volume,
            AvailabilityZone=az,
            Size=8,
            VolumeType="gp3",
            TagSpecifications=[
                {
                    "ResourceType": "volume",
                    "Tags": [{"Key": "Owner", "Value": "cg-attr-alice"}],
                }
            ],
        )
        manifest["volumes"].append(vol["VolumeId"])
    finally:
        iam.delete_access_key(UserName="cg-attr-alice", AccessKeyId=k_alice)

    # 2. Bob: untagged gp3 volume + snapshot (CloudTrail CreateVolume & CreateSnapshot)
    s_bob, k_bob = _user_session(iam, "cg-attr-bob", region)
    try:
        ec2 = s_bob.client("ec2")
        vol = _with_iam_propagation_retry(
            ec2.create_volume, AvailabilityZone=az, Size=10, VolumeType="gp3"
        )
        vol_id = vol["VolumeId"]
        manifest["volumes"].append(vol_id)
        snap = _with_iam_propagation_retry(
            ec2.create_snapshot, VolumeId=vol_id, Description="cg-attr-bob test snapshot"
        )
        manifest["snapshots"].append(snap["SnapshotId"])
    finally:
        iam.delete_access_key(UserName="cg-attr-bob", AccessKeyId=k_bob)

    # 3. Carol: untagged EIP + S3 bucket without lifecycle (CloudTrail CreateBucket)
    s_carol, k_carol = _user_session(iam, "cg-attr-carol", region)
    try:
        ec2 = s_carol.client("ec2")
        s3 = s_carol.client("s3")
        eip = _with_iam_propagation_retry(ec2.allocate_address, Domain="vpc")
        manifest["allocation_ids"].append(eip["AllocationId"])

        bucket_name = f"cg-attr-carol-{suffix}"
        create_kwargs: dict[str, Any] = {"Bucket": bucket_name}
        if region != "us-east-1":
            create_kwargs["CreateBucketConfiguration"] = {"LocationConstraint": region}
        _with_iam_propagation_retry(s3.create_bucket, **create_kwargs)
        manifest["buckets"].append(bucket_name)
    finally:
        iam.delete_access_key(UserName="cg-attr-carol", AccessKeyId=k_carol)

    # 4. Dave: mixed CreatedBy-tagged volume + untagged volume
    s_dave, k_dave = _user_session(iam, "cg-attr-dave", region)
    try:
        ec2 = s_dave.client("ec2")
        v1 = _with_iam_propagation_retry(
            ec2.create_volume,
            AvailabilityZone=az,
            Size=5,
            VolumeType="gp3",
            TagSpecifications=[
                {
                    "ResourceType": "volume",
                    "Tags": [{"Key": "CreatedBy", "Value": "cg-attr-dave"}],
                }
            ],
        )
        v2 = _with_iam_propagation_retry(
            ec2.create_volume, AvailabilityZone=az, Size=5, VolumeType="gp3"
        )
        manifest["volumes"].extend([v1["VolumeId"], v2["VolumeId"]])
    finally:
        iam.delete_access_key(UserName="cg-attr-dave", AccessKeyId=k_dave)

    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Create 4 IAM users & wasteful test resources.")
    parser.add_argument("--region", default="us-east-1")
    parser.add_argument("--profile", default=None)
    args = parser.parse_args()
    manifest = setup_environment(args.region, args.profile)
    print(
        f"Created 4-user attribution sandbox in {args.region}; manifest written to {MANIFEST_PATH}"
    )
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
