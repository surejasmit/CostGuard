from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from app.models.finding import RiskLevel
from app.scanners.base import BaseScanner, ScanContext, ScannedFinding, paginate, tags_to_dict


def _ensure_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


class SnapshotsAndAmisScanner(BaseScanner):
    """Detects old/orphaned EBS snapshots and unused AMIs."""

    name = "ebs_snapshots_and_amis"
    resource_types = ("ebs_snapshot", "ami")

    def __init__(
        self,
        snapshot_age_days: int = 90,
        orphaned_snapshot_age_days: int = 30,
        ami_age_days: int = 90,
    ) -> None:
        self.snapshot_age_days = snapshot_age_days
        self.orphaned_snapshot_age_days = orphaned_snapshot_age_days
        self.ami_age_days = ami_age_days

    def scan_region(self, ctx: ScanContext, region: str) -> list[ScannedFinding]:
        ec2 = ctx.client("ec2", region)

        amis: list[dict[str, Any]] = paginate(ec2, "describe_images", "Images", Owners=["self"])
        snapshots: list[dict[str, Any]] = paginate(
            ec2, "describe_snapshots", "Snapshots", OwnerIds=["self"]
        )
        volumes: list[dict[str, Any]] = paginate(ec2, "describe_volumes", "Volumes")
        reservations: list[dict[str, Any]] = paginate(ec2, "describe_instances", "Reservations")

        active_volume_ids = {v["VolumeId"] for v in volumes}
        in_use_ami_ids: set[str] = set()
        for res in reservations:
            for inst in res.get("Instances", []):
                state = inst.get("State", {}).get("Name")
                if state != "terminated" and inst.get("ImageId"):
                    in_use_ami_ids.add(inst["ImageId"])

        ami_snapshot_ids: set[str] = set()
        snapshot_sizes: dict[str, int] = {
            s["SnapshotId"]: int(s.get("VolumeSize", 0)) for s in snapshots
        }
        for image in amis:
            for bdm in image.get("BlockDeviceMappings", []):
                snap_id = bdm.get("Ebs", {}).get("SnapshotId")
                if snap_id:
                    ami_snapshot_ids.add(snap_id)

        findings: list[ScannedFinding] = []

        for snap in snapshots:
            snap_id = snap["SnapshotId"]
            if snap_id in ami_snapshot_ids:
                continue

            start_time = snap.get("StartTime")
            if not start_time:
                continue
            age_days = (ctx.now - _ensure_utc(start_time)).days
            source_vol = snap.get("VolumeId")
            is_orphaned = bool(source_vol and source_vol not in active_volume_ids)

            if age_days >= self.snapshot_age_days or (
                is_orphaned and age_days >= self.orphaned_snapshot_age_days
            ):
                size_gb = int(snap.get("VolumeSize", 0))
                savings = ctx.pricing.estimate_snapshot_monthly_cost(region, size_gb)
                reason = (
                    f"Orphaned EBS snapshot ({age_days}d old, {size_gb} GiB, "
                    f"source volume {source_vol} deleted)"
                    if is_orphaned
                    else f"Old EBS snapshot ({age_days}d old, {size_gb} GiB, not used by any AMI)"
                )
                findings.append(
                    ScannedFinding(
                        resource_id=snap_id,
                        resource_arn=(
                            f"arn:aws:ec2:{region}:{ctx.aws_account_id}:snapshot/{snap_id}"
                        ),
                        region=region,
                        resource_type="ebs_snapshot",
                        reason=reason,
                        evidence={
                            "volume_size_gb": size_gb,
                            "age_days": age_days,
                            "source_volume_id": source_vol,
                            "orphaned": is_orphaned,
                            "description": snap.get("Description"),
                        },
                        tags=tags_to_dict(snap.get("Tags")),
                        estimated_monthly_savings_usd=savings,
                        risk_level=RiskLevel.LOW,
                        recommended_action="delete_snapshot",
                    )
                )

        for image in amis:
            ami_id = image["ImageId"]
            if ami_id in in_use_ami_ids:
                continue

            creation_raw = image.get("CreationDate")
            if not creation_raw:
                continue
            created_at = _ensure_utc(datetime.fromisoformat(creation_raw.replace("Z", "+00:00")))
            age_days = (ctx.now - created_at).days
            if age_days < self.ami_age_days:
                continue

            backing_snaps = [
                bdm.get("Ebs", {}).get("SnapshotId")
                for bdm in image.get("BlockDeviceMappings", [])
                if bdm.get("Ebs", {}).get("SnapshotId")
            ]
            total_gb = sum(snapshot_sizes.get(sid, 0) for sid in backing_snaps)
            savings = (
                ctx.pricing.estimate_snapshot_monthly_cost(region, total_gb)
                if total_gb > 0
                else Decimal("0.00")
            )
            findings.append(
                ScannedFinding(
                    resource_id=ami_id,
                    resource_arn=f"arn:aws:ec2:{region}:{ctx.aws_account_id}:image/{ami_id}",
                    region=region,
                    resource_type="ami",
                    reason=(
                        f"Unused AMI ({age_days}d old, not referenced by any active EC2 instance)"
                    ),
                    evidence={
                        "name": image.get("Name"),
                        "age_days": age_days,
                        "backing_snapshot_ids": backing_snaps,
                        "total_backing_gb": total_gb,
                    },
                    tags=tags_to_dict(image.get("Tags")),
                    estimated_monthly_savings_usd=savings,
                    risk_level=RiskLevel.MEDIUM,
                    recommended_action="deregister_ami",
                )
            )

        return findings
