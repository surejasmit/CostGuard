from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from app.models.finding import RiskLevel
from app.scanners.base import BaseScanner, ScanContext, ScannedFinding, paginate, tags_to_dict


def _ensure_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


class StoppedEc2BillingScanner(BaseScanner):
    """Detects EC2 instances stopped for >= 30 days whose attached EBS volumes keep billing."""

    name = "ec2_stopped_billing"
    resource_types = ("stopped_ec2_ebs",)

    def __init__(self, stopped_age_days: int = 30) -> None:
        self.stopped_age_days = stopped_age_days

    def scan_region(self, ctx: ScanContext, region: str) -> list[ScannedFinding]:
        ec2 = ctx.client("ec2", region)
        reservations = paginate(
            ec2,
            "describe_instances",
            "Reservations",
            Filters=[{"Name": "instance-state-name", "Values": ["stopped"]}],
        )
        volumes: list[dict[str, Any]] = paginate(ec2, "describe_volumes", "Volumes")
        vol_by_id = {v["VolumeId"]: v for v in volumes}

        findings: list[ScannedFinding] = []
        for res in reservations:
            for inst in res.get("Instances", []):
                inst_id = inst["InstanceId"]
                ref_time = inst.get("LaunchTime")
                if not ref_time:
                    continue
                age_days = (ctx.now - _ensure_utc(ref_time)).days
                if age_days < self.stopped_age_days:
                    continue

                attached_ids = [
                    bdm.get("Ebs", {}).get("VolumeId")
                    for bdm in inst.get("BlockDeviceMappings", [])
                    if bdm.get("Ebs", {}).get("VolumeId")
                ]
                total_ebs_cost = Decimal("0.00")
                total_gb = 0
                for vid in attached_ids:
                    vol = vol_by_id.get(vid)
                    if vol:
                        size_gb = int(vol.get("Size", 0))
                        vtype = str(vol.get("VolumeType", "gp2"))
                        total_gb += size_gb
                        total_ebs_cost += ctx.pricing.estimate_ebs_monthly_cost(
                            region, vtype, size_gb
                        )

                if total_ebs_cost <= Decimal("0.00"):
                    continue

                findings.append(
                    ScannedFinding(
                        resource_id=inst_id,
                        resource_arn=f"arn:aws:ec2:{region}:{ctx.aws_account_id}:instance/{inst_id}",
                        region=region,
                        resource_type="stopped_ec2_ebs",
                        reason=(
                            f"Stopped EC2 instance '{inst_id}' ({age_days}d since launch) "
                            f"still billing {total_gb} GiB of attached EBS storage"
                        ),
                        evidence={
                            "instance_type": inst.get("InstanceType"),
                            "age_days": age_days,
                            "attached_volume_ids": attached_ids,
                            "total_ebs_gb": total_gb,
                        },
                        tags=tags_to_dict(inst.get("Tags")),
                        estimated_monthly_savings_usd=total_ebs_cost,
                        risk_level=RiskLevel.MEDIUM,
                        recommended_action="snapshot_and_terminate_stopped_ec2",
                    )
                )
        return findings
