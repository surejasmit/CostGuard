"""Clean up all AWS resources and the 4 temporary IAM users recorded in manifest.json."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

MANIFEST_PATH = Path(__file__).with_name("manifest.json")


def teardown(profile: str | None) -> None:
    if not MANIFEST_PATH.exists():
        print(f"No manifest found at {MANIFEST_PATH}; nothing to clean up.")
        return

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    region = manifest.get("region", "us-east-1")
    session = (
        boto3.Session(profile_name=profile, region_name=region)
        if profile
        else boto3.Session(region_name=region)
    )
    ec2 = session.client("ec2")
    s3 = session.client("s3")
    iam = session.client("iam")

    for alloc_id in manifest.get("allocation_ids", []):
        try:
            ec2.release_address(AllocationId=alloc_id)
            print(f"Released EIP {alloc_id}")
        except ClientError as exc:
            print(f"Skip EIP {alloc_id}: {exc}")

    for snap_id in manifest.get("snapshots", []):
        try:
            ec2.delete_snapshot(SnapshotId=snap_id)
            print(f"Deleted snapshot {snap_id}")
        except ClientError as exc:
            print(f"Skip snapshot {snap_id}: {exc}")

    instances = manifest.get("instances", [])
    if instances:
        try:
            ec2.terminate_instances(InstanceIds=instances)
            ec2.get_waiter("instance_terminated").wait(InstanceIds=instances)
            print(f"Terminated instances {instances}")
        except ClientError as exc:
            print(f"Skip instances {instances}: {exc}")

    for vol_id in manifest.get("volumes", []):
        try:
            ec2.delete_volume(VolumeId=vol_id)
            print(f"Deleted volume {vol_id}")
        except ClientError as exc:
            print(f"Skip volume {vol_id}: {exc}")

    for bucket in manifest.get("buckets", []):
        try:
            objs = s3.list_objects_v2(Bucket=bucket).get("Contents", [])
            if objs:
                s3.delete_objects(
                    Bucket=bucket,
                    Delete={"Objects": [{"Key": o["Key"]} for o in objs]},
                )
            s3.delete_bucket(Bucket=bucket)
            print(f"Deleted bucket {bucket}")
        except ClientError as exc:
            print(f"Skip bucket {bucket}: {exc}")

    for uname in manifest.get("users", []):
        try:
            for key in iam.list_access_keys(UserName=uname).get("AccessKeyMetadata", []):
                iam.delete_access_key(UserName=uname, AccessKeyId=key["AccessKeyId"])
            for pname in iam.list_user_policies(UserName=uname).get("PolicyNames", []):
                iam.delete_user_policy(UserName=uname, PolicyName=pname)
            iam.delete_user(UserName=uname)
            print(f"Deleted IAM user {uname}")
        except ClientError as exc:
            print(f"Skip IAM user {uname}: {exc}")

    MANIFEST_PATH.unlink(missing_ok=True)
    print("Teardown complete.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Tear down 4-user attribution sandbox.")
    parser.add_argument("--profile", default=None)
    args = parser.parse_args()
    teardown(args.profile)


if __name__ == "__main__":
    main()
