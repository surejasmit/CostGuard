from decimal import Decimal

from app.models.finding import RiskLevel
from app.scanners.base import BaseScanner, ScanContext, ScannedFinding, paginate, tags_to_dict

DEFAULT_REQUIRED_TAGS = ("owner", "environment")


class UntaggedResourcesScanner(BaseScanner):
    """Reports EC2 instances, EBS volumes, and RDS DBs missing required governance tags."""

    name = "governance_untagged_resources"
    resource_types = ("untagged_resource",)

    def __init__(self, required_tags: tuple[str, ...] = DEFAULT_REQUIRED_TAGS) -> None:
        self.required_tags = tuple(t.lower() for t in required_tags)

    def _missing_tags(self, tags: dict[str, str]) -> list[str]:
        lowered = {k.lower(): v for k, v in tags.items() if v.strip()}
        return [req for req in self.required_tags if req not in lowered]

    def scan_region(self, ctx: ScanContext, region: str) -> list[ScannedFinding]:
        ec2 = ctx.client("ec2", region)
        rds = ctx.client("rds", region)
        findings: list[ScannedFinding] = []

        # EC2 instances (non-terminated)
        for res in paginate(ec2, "describe_instances", "Reservations"):
            for inst in res.get("Instances", []):
                if inst.get("State", {}).get("Name") == "terminated":
                    continue
                tags = tags_to_dict(inst.get("Tags"))
                missing = self._missing_tags(tags)
                if missing:
                    inst_id = inst["InstanceId"]
                    findings.append(
                        ScannedFinding(
                            resource_id=inst_id,
                            resource_arn=(
                                f"arn:aws:ec2:{region}:{ctx.aws_account_id}:instance/{inst_id}"
                            ),
                            region=region,
                            resource_type="untagged_resource",
                            reason=(
                                f"EC2 instance '{inst_id}' missing required tags: "
                                f"{', '.join(missing)}"
                            ),
                            evidence={
                                "aws_resource_kind": "ec2_instance",
                                "missing_tags": missing,
                            },
                            tags=tags,
                            estimated_monthly_savings_usd=Decimal("0.00"),
                            risk_level=RiskLevel.LOW,
                            recommended_action="apply_required_tags",
                        )
                    )

        # EBS volumes
        for vol in paginate(ec2, "describe_volumes", "Volumes"):
            tags = tags_to_dict(vol.get("Tags"))
            missing = self._missing_tags(tags)
            if missing:
                vol_id = vol["VolumeId"]
                findings.append(
                    ScannedFinding(
                        resource_id=vol_id,
                        resource_arn=f"arn:aws:ec2:{region}:{ctx.aws_account_id}:volume/{vol_id}",
                        region=region,
                        resource_type="untagged_resource",
                        reason=f"EBS volume '{vol_id}' missing required tags: {', '.join(missing)}",
                        evidence={
                            "aws_resource_kind": "ebs_volume",
                            "missing_tags": missing,
                        },
                        tags=tags,
                        estimated_monthly_savings_usd=Decimal("0.00"),
                        risk_level=RiskLevel.LOW,
                        recommended_action="apply_required_tags",
                    )
                )

        # RDS instances
        for db in paginate(rds, "describe_db_instances", "DBInstances"):
            db_id = db["DBInstanceIdentifier"]
            db_arn = db.get("DBInstanceArn")
            tags = tags_to_dict(db.get("TagList"))
            missing = self._missing_tags(tags)
            if missing:
                findings.append(
                    ScannedFinding(
                        resource_id=db_id,
                        resource_arn=db_arn,
                        region=region,
                        resource_type="untagged_resource",
                        reason=(
                            f"RDS instance '{db_id}' missing required tags: {', '.join(missing)}"
                        ),
                        evidence={
                            "aws_resource_kind": "rds_instance",
                            "missing_tags": missing,
                        },
                        tags=tags,
                        estimated_monthly_savings_usd=Decimal("0.00"),
                        risk_level=RiskLevel.LOW,
                        recommended_action="apply_required_tags",
                    )
                )

        return findings
