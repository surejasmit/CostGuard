from typing import Any

from app.models.finding import RiskLevel
from app.scanners.base import BaseScanner, ScanContext, ScannedFinding, paginate, tags_to_dict


class UnattachedEbsVolumesScanner(BaseScanner):
    """Detects EBS volumes in 'available' state with no active EC2 attachment."""

    name = "ebs_unattached_volumes"
    resource_types = ("ebs_volume",)

    def scan_region(self, ctx: ScanContext, region: str) -> list[ScannedFinding]:
        ec2 = ctx.client("ec2", region)
        volumes: list[dict[str, Any]] = paginate(
            ec2,
            "describe_volumes",
            "Volumes",
            Filters=[{"Name": "status", "Values": ["available"]}],
        )

        findings: list[ScannedFinding] = []
        for vol in volumes:
            if vol.get("Attachments"):
                continue

            vol_id = vol["VolumeId"]
            size_gb = int(vol.get("Size", 0))
            vol_type = str(vol.get("VolumeType", "gp2"))
            az = vol.get("AvailabilityZone", "")
            tags = tags_to_dict(vol.get("Tags"))
            savings = ctx.pricing.estimate_ebs_monthly_cost(region, vol_type, size_gb)

            create_time = vol.get("CreateTime")
            findings.append(
                ScannedFinding(
                    resource_id=vol_id,
                    resource_arn=f"arn:aws:ec2:{region}:{ctx.aws_account_id}:volume/{vol_id}",
                    region=region,
                    resource_type="ebs_volume",
                    reason=f"Unattached {size_gb} GiB {vol_type} EBS volume in {az}",
                    evidence={
                        "size_gb": size_gb,
                        "volume_type": vol_type,
                        "iops": vol.get("Iops"),
                        "availability_zone": az,
                        "encrypted": bool(vol.get("Encrypted", False)),
                        "snapshot_id": vol.get("SnapshotId"),
                        "create_time": create_time.isoformat() if create_time else None,
                    },
                    tags=tags,
                    estimated_monthly_savings_usd=savings,
                    risk_level=RiskLevel.LOW,
                    recommended_action="delete_volume",
                )
            )
        return findings
