from datetime import UTC, datetime, timedelta
from typing import Any

from botocore.exceptions import ClientError

from app.models.finding import Finding
from app.models.remediation_job import RemediationJob
from app.remediators.base import (
    BaseRemediator,
    GuardrailViolationError,
    RemediationContext,
    RemediationResult,
)
from app.scanners.base import tags_to_dict, with_backoff


def _ensure_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


class DeleteVolumeRemediator(BaseRemediator):
    action_type = "delete_volume"
    supports_rollback = True

    def dry_run_plan(self, finding: Finding) -> dict[str, Any]:
        return {
            "action": self.action_type,
            "region": finding.region,
            "resource_id": finding.resource_id,
            "steps": [
                (
                    f"Verify EBS volume {finding.resource_id} is unattached "
                    "and not tagged costguard:ignore"
                ),
                f"Create EBS snapshot backup of {finding.resource_id}",
                f"Delete EBS volume {finding.resource_id}",
            ],
            "supports_rollback": True,
            "estimated_monthly_savings_usd": float(finding.estimated_monthly_savings_usd),
        }

    def execute(self, ctx: RemediationContext, finding: Finding) -> RemediationResult:
        ec2 = ctx.client("ec2", finding.region)
        vol_id = finding.resource_id
        try:
            resp = with_backoff(ec2.describe_volumes, VolumeIds=[vol_id])
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") == "InvalidVolume.NotFound":
                return RemediationResult(
                    details={"idempotent_noop": True, "reason": "Volume already deleted"}
                )
            raise

        vols = resp.get("Volumes", [])
        if not vols:
            return RemediationResult(
                details={"idempotent_noop": True, "reason": "Volume already deleted"}
            )
        vol = vols[0]
        self.assert_not_ignored(tags_to_dict(vol.get("Tags")))

        if vol.get("Attachments") or vol.get("State") != "available":
            raise GuardrailViolationError(
                f"Volume {vol_id} is no longer unattached (state={vol.get('State')})"
            )

        snap = with_backoff(
            ec2.create_snapshot,
            VolumeId=vol_id,
            Description=f"CostGuard pre-delete backup for {vol_id}",
            TagSpecifications=[
                {
                    "ResourceType": "snapshot",
                    "Tags": [
                        {"Key": "CreatedBy", "Value": "CostGuard"},
                        {"Key": "SourceVolumeId", "Value": vol_id},
                    ],
                }
            ],
        )
        snap_id = snap["SnapshotId"]
        backup_ref = {
            "snapshot_id": snap_id,
            "availability_zone": vol.get("AvailabilityZone"),
            "volume_type": vol.get("VolumeType", "gp3"),
            "size_gb": int(vol.get("Size", 0)),
            "encrypted": bool(vol.get("Encrypted", False)),
        }

        with_backoff(ec2.delete_volume, VolumeId=vol_id)
        return RemediationResult(
            backup_ref=backup_ref,
            details={"deleted_volume_id": vol_id, "backup_snapshot_id": snap_id},
        )

    def rollback(
        self, ctx: RemediationContext, job: RemediationJob, finding: Finding
    ) -> dict[str, Any]:
        snap_id = job.backup_ref.get("snapshot_id")
        az = job.backup_ref.get("availability_zone")
        if not snap_id or not az:
            raise GuardrailViolationError("Missing snapshot_id or availability_zone in backup_ref")

        ec2 = ctx.client("ec2", finding.region)
        restored = with_backoff(
            ec2.create_volume,
            SnapshotId=snap_id,
            AvailabilityZone=az,
            VolumeType=job.backup_ref.get("volume_type", "gp3"),
            TagSpecifications=[
                {
                    "ResourceType": "volume",
                    "Tags": [{"Key": "RestoredBy", "Value": "CostGuard"}],
                }
            ],
        )
        return {"restored_volume_id": restored["VolumeId"], "from_snapshot_id": snap_id}


class StopInstanceRemediator(BaseRemediator):
    action_type = "stop_instance"
    supports_rollback = True

    def dry_run_plan(self, finding: Finding) -> dict[str, Any]:
        return {
            "action": self.action_type,
            "region": finding.region,
            "resource_id": finding.resource_id,
            "steps": [
                (
                    f"Verify EC2 instance {finding.resource_id} is running "
                    "and not tagged costguard:ignore"
                ),
                f"Stop EC2 instance {finding.resource_id}",
            ],
            "supports_rollback": True,
            "estimated_monthly_savings_usd": float(finding.estimated_monthly_savings_usd),
        }

    def execute(self, ctx: RemediationContext, finding: Finding) -> RemediationResult:
        ec2 = ctx.client("ec2", finding.region)
        inst_id = finding.resource_id
        try:
            resp = with_backoff(ec2.describe_instances, InstanceIds=[inst_id])
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") == "InvalidInstanceID.NotFound":
                return RemediationResult(
                    details={"idempotent_noop": True, "reason": "Instance not found"}
                )
            raise

        instances = [i for r in resp.get("Reservations", []) for i in r.get("Instances", [])]
        if not instances:
            return RemediationResult(
                details={"idempotent_noop": True, "reason": "Instance not found"}
            )

        inst = instances[0]
        self.assert_not_ignored(tags_to_dict(inst.get("Tags")))
        state = inst.get("State", {}).get("Name", "")
        if state in {"stopped", "stopping", "terminated"}:
            return RemediationResult(
                backup_ref={"instance_id": inst_id, "previous_state": state},
                details={"idempotent_noop": True, "state": state},
            )

        with_backoff(ec2.stop_instances, InstanceIds=[inst_id])
        return RemediationResult(
            backup_ref={"instance_id": inst_id, "previous_state": state},
            details={"stopped_instance_id": inst_id},
        )

    def rollback(
        self, ctx: RemediationContext, job: RemediationJob, finding: Finding
    ) -> dict[str, Any]:
        ec2 = ctx.client("ec2", finding.region)
        inst_id = job.backup_ref.get("instance_id") or finding.resource_id
        with_backoff(ec2.start_instances, InstanceIds=[inst_id])
        return {"started_instance_id": inst_id}


class ReleaseEipRemediator(BaseRemediator):
    action_type = "release_eip"
    supports_rollback = False

    def dry_run_plan(self, finding: Finding) -> dict[str, Any]:
        return {
            "action": self.action_type,
            "region": finding.region,
            "resource_id": finding.resource_id,
            "steps": [
                f"Verify Elastic IP {finding.resource_id} is still unassociated",
                f"Release Elastic IP {finding.resource_id}",
            ],
            "supports_rollback": False,
            "estimated_monthly_savings_usd": float(finding.estimated_monthly_savings_usd),
        }

    def execute(self, ctx: RemediationContext, finding: Finding) -> RemediationResult:
        ec2 = ctx.client("ec2", finding.region)
        alloc_id = finding.resource_id
        try:
            resp = with_backoff(ec2.describe_addresses, AllocationIds=[alloc_id])
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") == "InvalidAllocationID.NotFound":
                return RemediationResult(
                    details={"idempotent_noop": True, "reason": "EIP already released"}
                )
            raise

        addrs = resp.get("Addresses", [])
        if not addrs:
            return RemediationResult(
                details={"idempotent_noop": True, "reason": "EIP already released"}
            )
        addr = addrs[0]
        self.assert_not_ignored(tags_to_dict(addr.get("Tags")))
        if addr.get("AssociationId") or addr.get("InstanceId") or addr.get("NetworkInterfaceId"):
            raise GuardrailViolationError(f"Elastic IP {alloc_id} is now associated")

        with_backoff(ec2.release_address, AllocationId=alloc_id)
        return RemediationResult(
            backup_ref={"allocation_id": alloc_id, "public_ip": addr.get("PublicIp")},
            details={"released_allocation_id": alloc_id},
        )


class DeleteSnapshotRemediator(BaseRemediator):
    action_type = "delete_snapshot"
    supports_rollback = False

    def dry_run_plan(self, finding: Finding) -> dict[str, Any]:
        return {
            "action": self.action_type,
            "region": finding.region,
            "resource_id": finding.resource_id,
            "steps": [f"Delete orphaned/old EBS snapshot {finding.resource_id}"],
            "supports_rollback": False,
            "estimated_monthly_savings_usd": float(finding.estimated_monthly_savings_usd),
        }

    def execute(self, ctx: RemediationContext, finding: Finding) -> RemediationResult:
        ec2 = ctx.client("ec2", finding.region)
        snap_id = finding.resource_id
        try:
            resp = with_backoff(ec2.describe_snapshots, SnapshotIds=[snap_id])
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") == "InvalidSnapshot.NotFound":
                return RemediationResult(
                    details={"idempotent_noop": True, "reason": "Snapshot already deleted"}
                )
            raise

        snaps = resp.get("Snapshots", [])
        if snaps:
            self.assert_not_ignored(tags_to_dict(snaps[0].get("Tags")))
        with_backoff(ec2.delete_snapshot, SnapshotId=snap_id)
        return RemediationResult(
            backup_ref={"snapshot_id": snap_id},
            details={"deleted_snapshot_id": snap_id},
        )


class DeleteLoadBalancerRemediator(BaseRemediator):
    action_type = "delete_load_balancer"
    supports_rollback = False

    def dry_run_plan(self, finding: Finding) -> dict[str, Any]:
        return {
            "action": self.action_type,
            "region": finding.region,
            "resource_id": finding.resource_id,
            "steps": [f"Delete idle load balancer {finding.resource_arn or finding.resource_id}"],
            "supports_rollback": False,
            "estimated_monthly_savings_usd": float(finding.estimated_monthly_savings_usd),
        }

    def execute(self, ctx: RemediationContext, finding: Finding) -> RemediationResult:
        elbv2 = ctx.client("elbv2", finding.region)
        lb_arn = finding.resource_arn
        if not lb_arn:
            lbs = with_backoff(elbv2.describe_load_balancers, Names=[finding.resource_id]).get(
                "LoadBalancers", []
            )
            if not lbs:
                return RemediationResult(
                    details={"idempotent_noop": True, "reason": "LB not found"}
                )
            lb_arn = lbs[0]["LoadBalancerArn"]

        try:
            tags_resp = with_backoff(elbv2.describe_tags, ResourceArns=[lb_arn])
            for td in tags_resp.get("TagDescriptions", []):
                self.assert_not_ignored(tags_to_dict(td.get("Tags")))
            with_backoff(elbv2.delete_load_balancer, LoadBalancerArn=lb_arn)
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") == "LoadBalancerNotFound":
                return RemediationResult(
                    details={"idempotent_noop": True, "reason": "LB already deleted"}
                )
            raise

        return RemediationResult(
            backup_ref={"load_balancer_arn": lb_arn, "name": finding.resource_id},
            details={"deleted_load_balancer_arn": lb_arn},
        )


class AddS3LifecycleRemediator(BaseRemediator):
    action_type = "add_s3_lifecycle"
    supports_rollback = True

    def dry_run_plan(self, finding: Finding) -> dict[str, Any]:
        return {
            "action": self.action_type,
            "region": finding.region,
            "resource_id": finding.resource_id,
            "steps": [
                f"Apply CostGuard lifecycle rule (abort multipart 7d, expire noncurrent 30d) on s3://{finding.resource_id}"
            ],
            "supports_rollback": True,
            "estimated_monthly_savings_usd": float(finding.estimated_monthly_savings_usd),
        }

    def execute(self, ctx: RemediationContext, finding: Finding) -> RemediationResult:
        s3 = ctx.client("s3", finding.region)
        bucket = finding.resource_id
        try:
            tag_resp = with_backoff(s3.get_bucket_tagging, Bucket=bucket)
            self.assert_not_ignored(tags_to_dict(tag_resp.get("TagSet")))
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") != "NoSuchTagSet":
                raise

        previous_rules: list[dict[str, Any]] = []
        try:
            existing = with_backoff(s3.get_bucket_lifecycle_configuration, Bucket=bucket)
            previous_rules = list(existing.get("Rules", []))
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") != "NoSuchLifecycleConfiguration":
                raise

        new_rule = {
            "ID": "costguard-default-cleanup",
            "Status": "Enabled",
            "Filter": {"Prefix": ""},
            "AbortIncompleteMultipartUpload": {"DaysAfterInitiation": 7},
            "NoncurrentVersionExpiration": {"NoncurrentDays": 30},
        }
        updated_rules = [r for r in previous_rules if r.get("ID") != "costguard-default-cleanup"]
        updated_rules.append(new_rule)

        with_backoff(
            s3.put_bucket_lifecycle_configuration,
            Bucket=bucket,
            LifecycleConfiguration={"Rules": updated_rules},
        )
        return RemediationResult(
            backup_ref={"bucket_name": bucket, "previous_rules": previous_rules},
            details={"bucket_name": bucket, "rule_id": "costguard-default-cleanup"},
        )

    def rollback(
        self, ctx: RemediationContext, job: RemediationJob, finding: Finding
    ) -> dict[str, Any]:
        s3 = ctx.client("s3", finding.region)
        bucket = job.backup_ref.get("bucket_name") or finding.resource_id
        prev = job.backup_ref.get("previous_rules") or []
        if not prev:
            with_backoff(s3.delete_bucket_lifecycle, Bucket=bucket)
            return {"bucket_name": bucket, "lifecycle_removed": True}
        with_backoff(
            s3.put_bucket_lifecycle_configuration,
            Bucket=bucket,
            LifecycleConfiguration={"Rules": prev},
        )
        return {"bucket_name": bucket, "restored_rules_count": len(prev)}


class AbortMultipartUploadsRemediator(BaseRemediator):
    action_type = "abort_multipart_uploads"
    supports_rollback = False

    def __init__(self, stale_days: int = 7) -> None:
        self.stale_days = stale_days

    def dry_run_plan(self, finding: Finding) -> dict[str, Any]:
        return {
            "action": self.action_type,
            "region": finding.region,
            "resource_id": finding.resource_id,
            "steps": [
                f"Abort incomplete multipart uploads older than {self.stale_days}d in s3://{finding.resource_id}"
            ],
            "supports_rollback": False,
            "estimated_monthly_savings_usd": float(finding.estimated_monthly_savings_usd),
        }

    def execute(self, ctx: RemediationContext, finding: Finding) -> RemediationResult:
        s3 = ctx.client("s3", finding.region)
        bucket = finding.resource_id
        try:
            tag_resp = with_backoff(s3.get_bucket_tagging, Bucket=bucket)
            self.assert_not_ignored(tags_to_dict(tag_resp.get("TagSet")))
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") != "NoSuchTagSet":
                raise

        cutoff = ctx.now - timedelta(days=self.stale_days)
        uploads = with_backoff(s3.list_multipart_uploads, Bucket=bucket).get("Uploads", [])
        aborted = 0
        for u in uploads:
            initiated = u.get("Initiated")
            if initiated and _ensure_utc(initiated) <= cutoff:
                with_backoff(
                    s3.abort_multipart_upload,
                    Bucket=bucket,
                    Key=u["Key"],
                    UploadId=u["UploadId"],
                )
                aborted += 1

        return RemediationResult(
            backup_ref={"bucket_name": bucket},
            details={"bucket_name": bucket, "aborted_uploads_count": aborted},
        )
