from datetime import timedelta
from typing import Any

from app.models.finding import RiskLevel
from app.scanners.base import (
    BaseScanner,
    ScanContext,
    ScannedFinding,
    paginate,
    tags_to_dict,
    with_backoff,
)


class IdleEc2InstancesScanner(BaseScanner):
    """Detects running EC2 instances with low CPU and network traffic over 14 days."""

    name = "ec2_idle_instances"
    resource_types = ("ec2_instance",)

    def __init__(
        self,
        lookback_days: int = 14,
        cpu_threshold_pct: float = 5.0,
        daily_network_threshold_bytes: float = 5_000_000.0,
    ) -> None:
        self.lookback_days = lookback_days
        self.cpu_threshold_pct = cpu_threshold_pct
        self.daily_network_threshold_bytes = daily_network_threshold_bytes

    def _get_daily_avg(
        self,
        cw: Any,
        instance_id: str,
        metric_name: str,
        statistic: str,
        start_time: Any,
        end_time: Any,
    ) -> list[float]:
        resp = with_backoff(
            cw.get_metric_statistics,
            Namespace="AWS/EC2",
            MetricName=metric_name,
            Dimensions=[{"Name": "InstanceId", "Value": instance_id}],
            StartTime=start_time,
            EndTime=end_time,
            Period=86400,
            Statistics=[statistic],
        )
        return [float(dp[statistic]) for dp in resp.get("Datapoints", []) if statistic in dp]

    def scan_region(self, ctx: ScanContext, region: str) -> list[ScannedFinding]:
        ec2 = ctx.client("ec2", region)
        cw = ctx.client("cloudwatch", region)

        reservations = paginate(
            ec2,
            "describe_instances",
            "Reservations",
            Filters=[{"Name": "instance-state-name", "Values": ["running"]}],
        )

        end_time = ctx.now
        start_time = end_time - timedelta(days=self.lookback_days)
        findings: list[ScannedFinding] = []

        for res in reservations:
            for inst in res.get("Instances", []):
                instance_id = inst["InstanceId"]
                instance_type = inst.get("InstanceType", "t3.micro")
                tags = tags_to_dict(inst.get("Tags"))

                cpu_points = self._get_daily_avg(
                    cw, instance_id, "CPUUtilization", "Average", start_time, end_time
                )
                if not cpu_points:
                    continue

                net_in = self._get_daily_avg(
                    cw, instance_id, "NetworkIn", "Sum", start_time, end_time
                )
                net_out = self._get_daily_avg(
                    cw, instance_id, "NetworkOut", "Sum", start_time, end_time
                )

                avg_cpu = sum(cpu_points) / len(cpu_points)
                max_cpu = max(cpu_points)
                avg_daily_net = (
                    (sum(net_in) + sum(net_out)) / max(len(net_in), len(net_out), 1)
                    if (net_in or net_out)
                    else 0.0
                )

                if (
                    avg_cpu < self.cpu_threshold_pct
                    and avg_daily_net < self.daily_network_threshold_bytes
                ):
                    stop_savings = ctx.pricing.estimate_ec2_monthly_cost(region, instance_type)
                    rightsize_savings, rightsize_target = (
                        ctx.pricing.estimate_ec2_rightsizing_savings(region, instance_type)
                    )
                    suggestion = (
                        f"stop or rightsize to {rightsize_target}"
                        if rightsize_target
                        else "stop instance"
                    )
                    findings.append(
                        ScannedFinding(
                            resource_id=instance_id,
                            resource_arn=(
                                f"arn:aws:ec2:{region}:{ctx.aws_account_id}:instance/{instance_id}"
                            ),
                            region=region,
                            resource_type="ec2_instance",
                            reason=(
                                f"Idle {instance_type} instance: avg CPU {avg_cpu:.2f}% "
                                f"and {avg_daily_net / 1_000_000:.2f} MB/day network over "
                                f"{self.lookback_days}d ({suggestion})"
                            ),
                            evidence={
                                "instance_type": instance_type,
                                "lookback_days": self.lookback_days,
                                "datapoint_days": len(cpu_points),
                                "avg_cpu_pct": round(avg_cpu, 2),
                                "max_cpu_pct": round(max_cpu, 2),
                                "avg_daily_network_bytes": round(avg_daily_net, 2),
                                "rightsize_suggestion": rightsize_target,
                                "rightsize_monthly_savings_usd": float(rightsize_savings),
                                "stop_monthly_savings_usd": float(stop_savings),
                            },
                            tags=tags,
                            estimated_monthly_savings_usd=stop_savings,
                            risk_level=RiskLevel.MEDIUM,
                            recommended_action="stop_instance",
                        )
                    )
        return findings
