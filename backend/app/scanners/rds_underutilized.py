from datetime import timedelta
from decimal import Decimal
from typing import Any

from botocore.exceptions import ClientError

from app.models.finding import RiskLevel
from app.scanners.base import (
    BaseScanner,
    ScanContext,
    ScannedFinding,
    paginate,
    tags_to_dict,
    with_backoff,
)


class UnderutilizedRdsScanner(BaseScanner):
    """Detects underutilized running RDS instances and stopped RDS instances billing storage."""

    name = "rds_underutilized_instances"
    resource_types = ("rds_instance",)

    def __init__(self, lookback_days: int = 14, cpu_threshold_pct: float = 5.0) -> None:
        self.lookback_days = lookback_days
        self.cpu_threshold_pct = cpu_threshold_pct

    def _rds_tags(self, rds: Any, arn: str) -> dict[str, str]:
        try:
            resp = with_backoff(rds.list_tags_for_resource, ResourceName=arn)
            return tags_to_dict(resp.get("TagList"))
        except ClientError:
            return {}

    def _metric_values(
        self,
        cw: Any,
        db_id: str,
        metric_name: str,
        statistic: str,
        start_time: Any,
        end_time: Any,
    ) -> list[float]:
        resp = with_backoff(
            cw.get_metric_statistics,
            Namespace="AWS/RDS",
            MetricName=metric_name,
            Dimensions=[{"Name": "DBInstanceIdentifier", "Value": db_id}],
            StartTime=start_time,
            EndTime=end_time,
            Period=86400,
            Statistics=[statistic],
        )
        return [float(dp[statistic]) for dp in resp.get("Datapoints", []) if statistic in dp]

    def scan_region(self, ctx: ScanContext, region: str) -> list[ScannedFinding]:
        rds = ctx.client("rds", region)
        cw = ctx.client("cloudwatch", region)

        instances = paginate(rds, "describe_db_instances", "DBInstances")
        end_time = ctx.now
        start_time = end_time - timedelta(days=self.lookback_days)
        findings: list[ScannedFinding] = []

        for db in instances:
            db_id = db["DBInstanceIdentifier"]
            db_arn = db.get("DBInstanceArn")
            db_class = db.get("DBInstanceClass", "db.t3.micro")
            status = db.get("DBInstanceStatus", "")
            storage_gb = int(db.get("AllocatedStorage", 0))
            storage_type = db.get("StorageType", "gp2")
            tags = self._rds_tags(rds, db_arn) if db_arn else {}

            if status == "stopped":
                storage_cost = ctx.pricing.estimate_ebs_monthly_cost(
                    region, storage_type, storage_gb
                )
                findings.append(
                    ScannedFinding(
                        resource_id=db_id,
                        resource_arn=db_arn,
                        region=region,
                        resource_type="rds_instance",
                        reason=(
                            f"Stopped RDS instance '{db_id}' ({db_class}) still incurring "
                            f"{storage_gb} GiB {storage_type} storage billing"
                        ),
                        evidence={
                            "db_instance_class": db_class,
                            "db_status": status,
                            "engine": db.get("Engine"),
                            "allocated_storage_gb": storage_gb,
                            "storage_type": storage_type,
                        },
                        tags=tags,
                        estimated_monthly_savings_usd=storage_cost,
                        risk_level=RiskLevel.HIGH,
                        recommended_action="snapshot_and_delete_rds",
                    )
                )
                continue

            if status != "available":
                continue

            cpu_points = self._metric_values(
                cw, db_id, "CPUUtilization", "Average", start_time, end_time
            )
            if not cpu_points:
                continue

            conn_points = self._metric_values(
                cw, db_id, "DatabaseConnections", "Sum", start_time, end_time
            )
            avg_cpu = sum(cpu_points) / len(cpu_points)
            total_conns = sum(conn_points)

            if avg_cpu < self.cpu_threshold_pct and total_conns <= 1.0:
                monthly_compute = ctx.pricing.estimate_rds_monthly_cost(region, db_class)
                storage_cost = ctx.pricing.estimate_ebs_monthly_cost(
                    region, storage_type, storage_gb
                )
                # Conservative 50% savings estimate via downsizing or stopping non-prod DB
                estimated_savings = (
                    (monthly_compute * Decimal("0.50")) + storage_cost
                    if db.get("MultiAZ")
                    else monthly_compute * Decimal("0.50")
                ).quantize(Decimal("0.01"))
                findings.append(
                    ScannedFinding(
                        resource_id=db_id,
                        resource_arn=db_arn,
                        region=region,
                        resource_type="rds_instance",
                        reason=(
                            f"Underutilized RDS '{db_id}' ({db_class}): avg CPU {avg_cpu:.2f}%, "
                            f"{total_conns:.0f} connections over {self.lookback_days}d"
                        ),
                        evidence={
                            "db_instance_class": db_class,
                            "db_status": status,
                            "engine": db.get("Engine"),
                            "multi_az": bool(db.get("MultiAZ", False)),
                            "avg_cpu_pct": round(avg_cpu, 2),
                            "total_connections_14d": total_conns,
                            "full_compute_monthly_usd": float(monthly_compute),
                        },
                        tags=tags,
                        estimated_monthly_savings_usd=estimated_savings,
                        risk_level=RiskLevel.HIGH,
                        recommended_action="downsize_or_stop_rds",
                    )
                )

        return findings
