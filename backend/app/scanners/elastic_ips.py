from app.models.finding import RiskLevel
from app.scanners.base import BaseScanner, ScanContext, ScannedFinding, tags_to_dict, with_backoff


class UnassociatedElasticIpsScanner(BaseScanner):
    """Detects Elastic IPs that are allocated but not associated with an instance or ENI."""

    name = "ec2_unassociated_eips"
    resource_types = ("elastic_ip",)

    def scan_region(self, ctx: ScanContext, region: str) -> list[ScannedFinding]:
        ec2 = ctx.client("ec2", region)
        resp = with_backoff(ec2.describe_addresses)

        findings: list[ScannedFinding] = []
        monthly_cost = ctx.pricing.estimate_eip_monthly_cost(region)

        for addr in resp.get("Addresses", []):
            if (
                addr.get("AssociationId")
                or addr.get("InstanceId")
                or addr.get("NetworkInterfaceId")
            ):
                continue

            alloc_id = addr.get("AllocationId") or addr.get("PublicIp", "unknown")
            public_ip = addr.get("PublicIp", "")
            tags = tags_to_dict(addr.get("Tags"))

            findings.append(
                ScannedFinding(
                    resource_id=alloc_id,
                    resource_arn=(
                        f"arn:aws:ec2:{region}:{ctx.aws_account_id}:elastic-ip/{alloc_id}"
                    ),
                    region=region,
                    resource_type="elastic_ip",
                    reason=f"Unassociated Elastic IP ({public_ip}) incurring idle IPv4 charges",
                    evidence={
                        "allocation_id": addr.get("AllocationId"),
                        "public_ip": public_ip,
                        "domain": addr.get("Domain"),
                    },
                    tags=tags,
                    estimated_monthly_savings_usd=monthly_cost,
                    risk_level=RiskLevel.LOW,
                    recommended_action="release_eip",
                )
            )
        return findings
