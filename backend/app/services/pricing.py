import json
import logging
import threading
import time
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from botocore.exceptions import BotoCoreError, ClientError

logger = logging.getLogger(__name__)

HOURS_PER_MONTH = Decimal("730")

# Calibrated baseline fallback rates (USD) when AWS Price List API is unavailable.
_EBS_FALLBACK_PER_GB_MONTH: dict[str, Decimal] = {
    "gp2": Decimal("0.10"),
    "gp3": Decimal("0.08"),
    "io1": Decimal("0.125"),
    "io2": Decimal("0.125"),
    "st1": Decimal("0.045"),
    "sc1": Decimal("0.015"),
    "standard": Decimal("0.05"),
}

_EC2_FALLBACK_HOURLY_USD: dict[str, Decimal] = {
    "t3.nano": Decimal("0.0052"),
    "t3.micro": Decimal("0.0104"),
    "t3.small": Decimal("0.0208"),
    "t3.medium": Decimal("0.0416"),
    "t3.large": Decimal("0.0832"),
    "t3.xlarge": Decimal("0.1664"),
    "t3.2xlarge": Decimal("0.3328"),
    "t3a.micro": Decimal("0.0094"),
    "t3a.small": Decimal("0.0188"),
    "t3a.medium": Decimal("0.0376"),
    "t3a.large": Decimal("0.0752"),
    "m5.large": Decimal("0.096"),
    "m5.xlarge": Decimal("0.192"),
    "m5.2xlarge": Decimal("0.384"),
    "m5.4xlarge": Decimal("0.768"),
    "m6i.large": Decimal("0.096"),
    "m6i.xlarge": Decimal("0.192"),
    "c5.large": Decimal("0.085"),
    "c5.xlarge": Decimal("0.17"),
    "c5.2xlarge": Decimal("0.34"),
    "r5.large": Decimal("0.126"),
    "r5.xlarge": Decimal("0.252"),
    "r5.2xlarge": Decimal("0.504"),
}

_INSTANCE_SIZES_ORDER = [
    "nano",
    "micro",
    "small",
    "medium",
    "large",
    "xlarge",
    "2xlarge",
    "4xlarge",
    "8xlarge",
    "12xlarge",
    "16xlarge",
    "24xlarge",
]

_SNAPSHOT_FALLBACK_PER_GB_MONTH = Decimal("0.05")
_EIP_FALLBACK_HOURLY_USD = Decimal("0.005")
_LB_FALLBACK_HOURLY_USD = Decimal("0.0225")
_NAT_FALLBACK_HOURLY_USD = Decimal("0.045")
_RDS_FALLBACK_HOURLY_USD: dict[str, Decimal] = {
    "db.t3.micro": Decimal("0.017"),
    "db.t3.small": Decimal("0.034"),
    "db.t3.medium": Decimal("0.068"),
    "db.t3.large": Decimal("0.136"),
    "db.t4g.micro": Decimal("0.016"),
    "db.t4g.small": Decimal("0.032"),
    "db.t4g.medium": Decimal("0.065"),
    "db.m5.large": Decimal("0.171"),
    "db.m5.xlarge": Decimal("0.342"),
    "db.r5.large": Decimal("0.24"),
    "db.r5.xlarge": Decimal("0.48"),
}


def _quantize_usd(amount: Decimal) -> Decimal:
    return amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def suggest_smaller_instance_type(instance_type: str) -> str | None:
    """Return one-step smaller EC2 instance type within the same family, if applicable."""
    if "." not in instance_type:
        return None
    family, size = instance_type.split(".", 1)
    if size not in _INSTANCE_SIZES_ORDER:
        return None
    idx = _INSTANCE_SIZES_ORDER.index(size)
    if idx == 0:
        return None
    return f"{family}.{_INSTANCE_SIZES_ORDER[idx - 1]}"


def parse_ondemand_usd_from_product(product_json: str | dict[str, Any]) -> Decimal | None:
    """Extract the first positive OnDemand USD pricePerUnit from an AWS Price List product JSON."""
    data = json.loads(product_json) if isinstance(product_json, str) else product_json
    terms = data.get("terms", {}).get("OnDemand", {})
    for term in terms.values():
        for dim in term.get("priceDimensions", {}).values():
            usd_str = dim.get("pricePerUnit", {}).get("USD")
            if usd_str is not None:
                val = Decimal(str(usd_str))
                if val > Decimal("0"):
                    return val
    return None


class PricingService:
    """Cached AWS Price List estimator with deterministic fallback pricing."""

    def __init__(
        self,
        pricing_client: Any | None = None,
        cache_ttl_seconds: int = 86400,
        enable_remote_api: bool = True,
    ) -> None:
        self._client = pricing_client
        self._cache_ttl = cache_ttl_seconds
        self._enable_remote_api = enable_remote_api
        self._cache: dict[str, tuple[float, Decimal]] = {}
        self._lock = threading.Lock()

    def _get_pricing_client(self) -> Any:
        if self._client is None:
            # AWS Price List Query API is hosted in us-east-1 (and ap-south-1).
            from app.services.kms import _build_boto_session

            self._client = _build_boto_session().client("pricing", region_name="us-east-1")
        return self._client

    def _cache_get(self, key: str) -> Decimal | None:
        with self._lock:
            entry = self._cache.get(key)
            if not entry:
                return None
            expires_at, val = entry
            if time.monotonic() > expires_at:
                del self._cache[key]
                return None
            return val

    def _cache_set(self, key: str, value: Decimal) -> Decimal:
        with self._lock:
            self._cache[key] = (time.monotonic() + self._cache_ttl, value)
        return value

    def _query_price_list(self, service_code: str, filters: list[dict[str, str]]) -> Decimal | None:
        if not self._enable_remote_api:
            return None
        try:
            client = self._get_pricing_client()
            resp = client.get_products(
                ServiceCode=service_code,
                Filters=filters,
                MaxResults=10,
            )
            for raw_item in resp.get("PriceList", []):
                price = parse_ondemand_usd_from_product(raw_item)
                if price is not None:
                    return price
        except (ClientError, BotoCoreError, ValueError) as exc:
            logger.debug("Price List lookup fallback for %s: %s", service_code, type(exc).__name__)
        return None

    def get_ebs_gb_month_price(self, region: str, volume_type: str) -> Decimal:
        vtype = volume_type.lower()
        cache_key = f"ebs:{region}:{vtype}"
        cached = self._cache_get(cache_key)
        if cached is not None:
            return cached

        price = self._query_price_list(
            "AmazonEC2",
            [
                {"Type": "TERM_MATCH", "Field": "productFamily", "Value": "Storage"},
                {"Type": "TERM_MATCH", "Field": "regionCode", "Value": region},
                {"Type": "TERM_MATCH", "Field": "volumeApiName", "Value": vtype},
            ],
        )
        if price is None:
            price = _EBS_FALLBACK_PER_GB_MONTH.get(vtype, Decimal("0.10"))
        return self._cache_set(cache_key, price)

    def estimate_ebs_monthly_cost(self, region: str, volume_type: str, size_gb: int) -> Decimal:
        rate = self.get_ebs_gb_month_price(region, volume_type)
        return _quantize_usd(rate * Decimal(size_gb))

    def get_ec2_hourly_price(self, region: str, instance_type: str) -> Decimal:
        cache_key = f"ec2:{region}:{instance_type}"
        cached = self._cache_get(cache_key)
        if cached is not None:
            return cached

        price = self._query_price_list(
            "AmazonEC2",
            [
                {"Type": "TERM_MATCH", "Field": "productFamily", "Value": "Compute Instance"},
                {"Type": "TERM_MATCH", "Field": "regionCode", "Value": region},
                {"Type": "TERM_MATCH", "Field": "instanceType", "Value": instance_type},
                {"Type": "TERM_MATCH", "Field": "operatingSystem", "Value": "Linux"},
                {"Type": "TERM_MATCH", "Field": "tenancy", "Value": "Shared"},
                {"Type": "TERM_MATCH", "Field": "preInstalledSw", "Value": "NA"},
                {"Type": "TERM_MATCH", "Field": "capacitystatus", "Value": "Used"},
            ],
        )
        if price is None:
            price = _EC2_FALLBACK_HOURLY_USD.get(instance_type, Decimal("0.08"))
        return self._cache_set(cache_key, price)

    def estimate_ec2_monthly_cost(self, region: str, instance_type: str) -> Decimal:
        hourly = self.get_ec2_hourly_price(region, instance_type)
        return _quantize_usd(hourly * HOURS_PER_MONTH)

    def estimate_ec2_rightsizing_savings(
        self, region: str, current_type: str
    ) -> tuple[Decimal, str | None]:
        smaller = suggest_smaller_instance_type(current_type)
        current_monthly = self.estimate_ec2_monthly_cost(region, current_type)
        if not smaller:
            return current_monthly, None
        smaller_monthly = self.estimate_ec2_monthly_cost(region, smaller)
        savings = max(Decimal("0.00"), current_monthly - smaller_monthly)
        return _quantize_usd(savings), smaller

    def get_snapshot_gb_month_price(self, region: str) -> Decimal:
        cache_key = f"snapshot:{region}"
        cached = self._cache_get(cache_key)
        if cached is not None:
            return cached

        price = self._query_price_list(
            "AmazonEC2",
            [
                {"Type": "TERM_MATCH", "Field": "productFamily", "Value": "Storage Snapshot"},
                {"Type": "TERM_MATCH", "Field": "regionCode", "Value": region},
            ],
        )
        if price is None:
            price = _SNAPSHOT_FALLBACK_PER_GB_MONTH
        return self._cache_set(cache_key, price)

    def estimate_snapshot_monthly_cost(self, region: str, size_gb: int) -> Decimal:
        rate = self.get_snapshot_gb_month_price(region)
        return _quantize_usd(rate * Decimal(size_gb))

    def estimate_eip_monthly_cost(self, region: str) -> Decimal:
        cache_key = f"eip:{region}"
        cached = self._cache_get(cache_key)
        if cached is not None:
            return cached

        price = self._query_price_list(
            "AmazonVPC",
            [
                {"Type": "TERM_MATCH", "Field": "productFamily", "Value": "IP Address"},
                {"Type": "TERM_MATCH", "Field": "regionCode", "Value": region},
            ],
        )
        if price is None:
            price = _EIP_FALLBACK_HOURLY_USD
        monthly = _quantize_usd(price * HOURS_PER_MONTH)
        return self._cache_set(cache_key, monthly)

    def estimate_lb_monthly_cost(self, region: str, lb_type: str = "application") -> Decimal:
        cache_key = f"lb:{region}:{lb_type}"
        cached = self._cache_get(cache_key)
        if cached is not None:
            return cached

        family = (
            "Load Balancer-Application" if lb_type == "application" else "Load Balancer-Network"
        )
        price = self._query_price_list(
            "AWSELB",
            [
                {"Type": "TERM_MATCH", "Field": "productFamily", "Value": family},
                {"Type": "TERM_MATCH", "Field": "regionCode", "Value": region},
            ],
        )
        if price is None:
            price = _LB_FALLBACK_HOURLY_USD
        return self._cache_set(cache_key, _quantize_usd(price * HOURS_PER_MONTH))

    def estimate_nat_gateway_monthly_cost(self, region: str) -> Decimal:
        cache_key = f"nat:{region}"
        cached = self._cache_get(cache_key)
        if cached is not None:
            return cached

        price = self._query_price_list(
            "AmazonVPC",
            [
                {"Type": "TERM_MATCH", "Field": "productFamily", "Value": "NAT Gateway"},
                {"Type": "TERM_MATCH", "Field": "regionCode", "Value": region},
            ],
        )
        if price is None:
            price = _NAT_FALLBACK_HOURLY_USD
        return self._cache_set(cache_key, _quantize_usd(price * HOURS_PER_MONTH))

    def estimate_rds_monthly_cost(self, region: str, db_instance_class: str) -> Decimal:
        cache_key = f"rds:{region}:{db_instance_class}"
        cached = self._cache_get(cache_key)
        if cached is not None:
            return cached

        price = self._query_price_list(
            "AmazonRDS",
            [
                {"Type": "TERM_MATCH", "Field": "productFamily", "Value": "Database Instance"},
                {"Type": "TERM_MATCH", "Field": "regionCode", "Value": region},
                {"Type": "TERM_MATCH", "Field": "instanceType", "Value": db_instance_class},
            ],
        )
        if price is None:
            price = _RDS_FALLBACK_HOURLY_USD.get(db_instance_class, Decimal("0.10"))
        return self._cache_set(cache_key, _quantize_usd(price * HOURS_PER_MONTH))

    def estimate_rds_total_monthly_cost(
        self,
        region: str,
        db_instance_class: str,
        allocated_storage_gb: int = 0,
        *,
        storage_type: str = "gp2",
        multi_az: bool = False,
        status: str = "available",
    ) -> Decimal:
        """Estimate monthly RDS compute + storage USD cost (compute is $0 while stopped)."""
        compute = (
            Decimal("0.00")
            if status.lower() == "stopped"
            else self.estimate_rds_monthly_cost(region, db_instance_class)
        )
        storage_rate = self.get_ebs_gb_month_price(region, storage_type)
        storage = _quantize_usd(storage_rate * Decimal(max(0, allocated_storage_gb)))
        total = compute + storage
        if multi_az:
            total *= Decimal("2")
        return _quantize_usd(total)
