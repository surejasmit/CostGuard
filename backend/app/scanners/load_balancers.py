from datetime import timedelta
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


class IdleLoadBalancersScanner(BaseScanner):
    """Detects ALB/NLB load balancers with near-zero requests or no healthy targets."""

    name = "elbv2_idle_load_balancers"
    resource_types = ("load_balancer",)

    def __init__(self, lookback_days: int = 14, min_request_count: float = 10.0) -> None:
        self.lookback_days = lookback_days
        self.min_request_count = min_request_count

    def _lb_metric_sum(
        self,
        cw: Any,
        namespace: str,
        metric_name: str,
        lb_dimension: str,
        start_time: Any,
        end_time: Any,
    ) -> list[float]:
        resp = with_backoff(
            cw.get_metric_statistics,
            Namespace=namespace,
            MetricName=metric_name,
            Dimensions=[{"Name": "LoadBalancer", "Value": lb_dimension}],
            StartTime=start_time,
            EndTime=end_time,
            Period=86400,
            Statistics=["Sum"],
        )
        return [float(dp["Sum"]) for dp in resp.get("Datapoints", []) if "Sum" in dp]

    def _lb_tags(self, elbv2: Any, lb_arn: str) -> dict[str, str]:
        try:
            resp = with_backoff(elbv2.describe_tags, ResourceArns=[lb_arn])
            for desc in resp.get("TagDescriptions", []):
                if desc.get("ResourceArn") == lb_arn:
                    return tags_to_dict(desc.get("Tags"))
        except ClientError:
            pass
        return {}

    def _has_healthy_targets(self, elbv2: Any, tgs_for_lb: list[dict[str, Any]]) -> bool:
        if not tgs_for_lb:
            return False
        for tg in tgs_for_lb:
            health = with_backoff(elbv2.describe_target_health, TargetGroupArn=tg["TargetGroupArn"])
            for desc in health.get("TargetHealthDescriptions", []):
                if desc.get("TargetHealth", {}).get("State") == "healthy":
                    return True
        return False

    def scan_region(self, ctx: ScanContext, region: str) -> list[ScannedFinding]:
        elbv2 = ctx.client("elbv2", region)
        cw = ctx.client("cloudwatch", region)

        lbs = paginate(elbv2, "describe_load_balancers", "LoadBalancers")
        all_tgs = paginate(elbv2, "describe_target_groups", "TargetGroups")
        tgs_by_lb: dict[str, list[dict[str, Any]]] = {}
        for tg in all_tgs:
            for arn in tg.get("LoadBalancerArns", []):
                tgs_by_lb.setdefault(arn, []).append(tg)

        end_time = ctx.now
        start_time = end_time - timedelta(days=self.lookback_days)
        findings: list[ScannedFinding] = []

        for lb in lbs:
            lb_type = lb.get("Type", "application")
            if lb_type not in {"application", "network"}:
                continue

            lb_arn = lb["LoadBalancerArn"]
            lb_name = lb["LoadBalancerName"]
            # CloudWatch LoadBalancer dimension uses suffix after ':loadbalancer/'
            lb_dim = lb_arn.split(":loadbalancer/", 1)[-1]

            if lb_type == "application":
                points = self._lb_metric_sum(
                    cw, "AWS/ApplicationELB", "RequestCount", lb_dim, start_time, end_time
                )
            else:
                points = self._lb_metric_sum(
                    cw, "AWS/NetworkELB", "ProcessedBytes", lb_dim, start_time, end_time
                )

            healthy_targets = self._has_healthy_targets(elbv2, tgs_by_lb.get(lb_arn, []))
            total_traffic = sum(points)
            is_idle = (bool(points) and total_traffic < self.min_request_count) or (
                not healthy_targets and total_traffic == 0
            )
            if not is_idle:
                continue

            savings = ctx.pricing.estimate_lb_monthly_cost(region, lb_type)
            reason = (
                f"Idle {lb_type.upper()} '{lb_name}': "
                f"{'no healthy targets and ' if not healthy_targets else ''}"
                f"{total_traffic:.0f} total {'requests' if lb_type == 'application' else 'bytes'} "
                f"over {self.lookback_days}d"
            )
            findings.append(
                ScannedFinding(
                    resource_id=lb_name,
                    resource_arn=lb_arn,
                    region=region,
                    resource_type="load_balancer",
                    reason=reason,
                    evidence={
                        "load_balancer_type": lb_type,
                        "dns_name": lb.get("DNSName"),
                        "scheme": lb.get("Scheme"),
                        "has_healthy_targets": healthy_targets,
                        "total_traffic_14d": total_traffic,
                        "datapoint_days": len(points),
                    },
                    tags=self._lb_tags(elbv2, lb_arn),
                    estimated_monthly_savings_usd=savings,
                    risk_level=RiskLevel.MEDIUM,
                    recommended_action="delete_load_balancer",
                )
            )
        return findings
