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


class LowTrafficNatGatewaysScanner(BaseScanner):
    """Detects NAT Gateways with near-zero traffic over the lookback window."""

    name = "vpc_low_traffic_nat_gateways"
    resource_types = ("nat_gateway",)

    def __init__(self, lookback_days: int = 14, max_bytes_threshold: float = 10_000_000.0) -> None:
        self.lookback_days = lookback_days
        self.max_bytes_threshold = max_bytes_threshold

    def _nat_traffic_bytes(
        self,
        cw: Any,
        nat_id: str,
        metric_name: str,
        start_time: Any,
        end_time: Any,
    ) -> list[float]:
        resp = with_backoff(
            cw.get_metric_statistics,
            Namespace="AWS/NATGateway",
            MetricName=metric_name,
            Dimensions=[{"Name": "NatGatewayId", "Value": nat_id}],
            StartTime=start_time,
            EndTime=end_time,
            Period=86400,
            Statistics=["Sum"],
        )
        return [float(dp["Sum"]) for dp in resp.get("Datapoints", []) if "Sum" in dp]

    def scan_region(self, ctx: ScanContext, region: str) -> list[ScannedFinding]:
        ec2 = ctx.client("ec2", region)
        cw = ctx.client("cloudwatch", region)

        nats = paginate(
            ec2,
            "describe_nat_gateways",
            "NatGateways",
            Filter=[{"Name": "state", "Values": ["available"]}],
        )

        end_time = ctx.now
        start_time = end_time - timedelta(days=self.lookback_days)
        findings: list[ScannedFinding] = []
        monthly_cost = ctx.pricing.estimate_nat_gateway_monthly_cost(region)

        for nat in nats:
            nat_id = nat["NatGatewayId"]
            bytes_in = self._nat_traffic_bytes(
                cw, nat_id, "BytesInFromSource", start_time, end_time
            )
            bytes_out = self._nat_traffic_bytes(
                cw, nat_id, "BytesOutToDestination", start_time, end_time
            )
            if not bytes_in and not bytes_out:
                continue

            total_bytes = sum(bytes_in) + sum(bytes_out)
            if total_bytes < self.max_bytes_threshold:
                findings.append(
                    ScannedFinding(
                        resource_id=nat_id,
                        resource_arn=(
                            f"arn:aws:ec2:{region}:{ctx.aws_account_id}:natgateway/{nat_id}"
                        ),
                        region=region,
                        resource_type="nat_gateway",
                        reason=(
                            f"NAT Gateway '{nat_id}' transferred only "
                            f"{total_bytes / 1_000_000:.2f} MB over {self.lookback_days}d"
                        ),
                        evidence={
                            "vpc_id": nat.get("VpcId"),
                            "subnet_id": nat.get("SubnetId"),
                            "connectivity_type": nat.get("ConnectivityType"),
                            "total_bytes_14d": total_bytes,
                        },
                        tags=tags_to_dict(nat.get("Tags")),
                        estimated_monthly_savings_usd=monthly_cost,
                        risk_level=RiskLevel.MEDIUM,
                        recommended_action="delete_nat_gateway",
                    )
                )
        return findings
