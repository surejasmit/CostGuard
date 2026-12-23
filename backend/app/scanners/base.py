import random
import time
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any, TypeVar

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from app.models.finding import RiskLevel
from app.services.pricing import PricingService

T = TypeVar("T")

_THROTTLE_CODES = {
    "Throttling",
    "ThrottlingException",
    "RequestLimitExceeded",
    "TooManyRequestsException",
    "BandwidthLimitExceeded",
}

_BOTO_CONFIG = Config(
    retries={"max_attempts": 6, "mode": "adaptive"},
    connect_timeout=5,
    read_timeout=20,
)


def with_backoff(
    fn: Callable[..., T],
    *args: Any,
    max_attempts: int = 5,
    base_delay: float = 0.25,
    **kwargs: Any,
) -> T:
    """Execute a boto3 call with exponential backoff and jitter on throttling errors."""
    for attempt in range(1, max_attempts + 1):
        try:
            return fn(*args, **kwargs)
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            if code not in _THROTTLE_CODES or attempt == max_attempts:
                raise
            delay = base_delay * (2 ** (attempt - 1)) + random.uniform(0, 0.15)  # noqa: S311
            time.sleep(delay)
    raise RuntimeError("Unreachable backoff exit")


def paginate(
    client: Any,
    operation_name: str,
    result_key: str,
    **kwargs: Any,
) -> list[dict[str, Any]]:
    """Paginate any boto3 list/describe operation with throttling backoff."""
    paginator = client.get_paginator(operation_name)
    items: list[dict[str, Any]] = []
    iterator = iter(paginator.paginate(**kwargs))
    while True:
        try:
            page = with_backoff(next, iterator)
        except StopIteration:
            break
        items.extend(page.get(result_key, []))
    return items


def tags_to_dict(tags: list[dict[str, str]] | None) -> dict[str, str]:
    if not tags:
        return {}
    return {t["Key"]: t.get("Value", "") for t in tags if "Key" in t}


@dataclass(frozen=True)
class ScannedFinding:
    resource_id: str
    region: str
    resource_type: str
    reason: str
    evidence: dict[str, Any]
    estimated_monthly_savings_usd: Decimal
    risk_level: RiskLevel
    recommended_action: str
    resource_arn: str | None = None
    tags: dict[str, str] = field(default_factory=dict)


@dataclass
class ScanContext:
    aws_account_id: str
    session: boto3.Session
    pricing: PricingService
    now: datetime
    endpoint_url: str | None = None

    def client(self, service_name: str, region_name: str) -> Any:
        kwargs: dict[str, Any] = {
            "region_name": region_name,
            "config": _BOTO_CONFIG,
        }
        if self.endpoint_url:
            kwargs["endpoint_url"] = self.endpoint_url
        return self.session.client(service_name, **kwargs)


class BaseScanner(ABC):
    """Plugin interface for CostGuard AWS waste scanners."""

    name: str
    resource_types: tuple[str, ...]
    is_global: bool = False

    @abstractmethod
    def scan_region(self, ctx: ScanContext, region: str) -> list[ScannedFinding]:
        """Scan a single AWS region and return discovered waste findings."""
