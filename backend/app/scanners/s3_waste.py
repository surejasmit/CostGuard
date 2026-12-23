from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from botocore.exceptions import ClientError

from app.models.finding import RiskLevel
from app.scanners.base import BaseScanner, ScanContext, ScannedFinding, tags_to_dict, with_backoff


def _ensure_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


class S3WasteScanner(BaseScanner):
    """Detects S3 buckets missing lifecycle rules and stale incomplete multipart uploads."""

    name = "s3_lifecycle_and_multipart"
    resource_types = ("s3_bucket", "s3_multipart_upload")
    is_global = True

    def __init__(self, stale_multipart_days: int = 7) -> None:
        self.stale_multipart_days = stale_multipart_days

    def _bucket_region(self, s3: Any, bucket_name: str) -> str:
        try:
            loc = with_backoff(s3.get_bucket_location, Bucket=bucket_name).get("LocationConstraint")
            if not loc:
                return "us-east-1"
            if loc == "EU":
                return "eu-west-1"
            return str(loc)
        except ClientError:
            return "us-east-1"

    def _bucket_tags(self, s3: Any, bucket_name: str) -> dict[str, str]:
        try:
            resp = with_backoff(s3.get_bucket_tagging, Bucket=bucket_name)
            return tags_to_dict(resp.get("TagSet"))
        except ClientError:
            return {}

    def _has_lifecycle_rules(self, s3: Any, bucket_name: str) -> bool:
        try:
            resp = with_backoff(s3.get_bucket_lifecycle_configuration, Bucket=bucket_name)
            return bool(resp.get("Rules"))
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            if code in {"NoSuchLifecycleConfiguration", "NoSuchLifecycleConfigurationException"}:
                return False
            raise

    def scan_region(self, ctx: ScanContext, region: str) -> list[ScannedFinding]:
        s3 = ctx.client("s3", region)
        buckets = with_backoff(s3.list_buckets).get("Buckets", [])
        findings: list[ScannedFinding] = []
        cutoff = ctx.now - timedelta(days=self.stale_multipart_days)

        for bucket in buckets:
            name = bucket["Name"]
            b_region = self._bucket_region(s3, name)
            regional_s3 = ctx.client("s3", b_region)
            tags = self._bucket_tags(regional_s3, name)
            arn = f"arn:aws:s3:::{name}"

            if not self._has_lifecycle_rules(regional_s3, name):
                findings.append(
                    ScannedFinding(
                        resource_id=name,
                        resource_arn=arn,
                        region=b_region,
                        resource_type="s3_bucket",
                        reason=f"S3 bucket '{name}' has no lifecycle management rules",
                        evidence={"bucket_name": name, "lifecycle_rules_count": 0},
                        tags=tags,
                        # Informational/conservative minimum until object-level inventory is added
                        estimated_monthly_savings_usd=Decimal("0.00"),
                        risk_level=RiskLevel.LOW,
                        recommended_action="add_s3_lifecycle",
                    )
                )

            mp_resp = with_backoff(regional_s3.list_multipart_uploads, Bucket=name)
            stale_uploads = [
                u
                for u in mp_resp.get("Uploads", [])
                if u.get("Initiated") and _ensure_utc(u["Initiated"]) <= cutoff
            ]
            if stale_uploads:
                findings.append(
                    ScannedFinding(
                        resource_id=name,
                        resource_arn=arn,
                        region=b_region,
                        resource_type="s3_multipart_upload",
                        reason=(
                            f"S3 bucket '{name}' has {len(stale_uploads)} incomplete multipart "
                            f"upload(s) older than {self.stale_multipart_days} days"
                        ),
                        evidence={
                            "bucket_name": name,
                            "stale_uploads_count": len(stale_uploads),
                            "sample_keys": [u.get("Key") for u in stale_uploads[:5]],
                        },
                        tags=tags,
                        estimated_monthly_savings_usd=Decimal("1.00"),
                        risk_level=RiskLevel.LOW,
                        recommended_action="abort_multipart_uploads",
                    )
                )

        return findings
