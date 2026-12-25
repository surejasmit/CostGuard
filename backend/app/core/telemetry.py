import logging
import time

from fastapi import Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from starlette.middleware.base import BaseHTTPMiddleware

logger = logging.getLogger(__name__)

# Note: metric names match deploy/helm/costguard/templates/analysis-template.yaml
HTTP_REQUESTS_TOTAL = Counter(
    "http_requests_total",
    "Total HTTP requests handled by CostGuard API",
    ["method", "path", "status"],
)
HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "path"],
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
)
SCAN_DURATION_SECONDS = Histogram(
    "costguard_scan_duration_seconds",
    "Duration of AWS waste scans in seconds",
    ["status"],
    buckets=(0.5, 1.0, 5.0, 15.0, 30.0, 60.0, 120.0, 300.0),
)
SCAN_JOBS_TOTAL = Counter(
    "costguard_scan_jobs_total",
    "Total AWS waste scans executed",
    ["trigger", "status"],
)
FINDINGS_DISCOVERED_TOTAL = Counter(
    "costguard_findings_discovered_total",
    "Findings discovered across scans",
    ["resource_type"],
)
MONTHLY_SAVINGS_FOUND_USD = Gauge(
    "costguard_monthly_savings_discovered_usd",
    "Most recent scan estimated monthly waste in USD",
    ["aws_account_id"],
)
REMEDIATIONS_TOTAL = Counter(
    "costguard_remediations_total",
    "Total remediation actions executed",
    ["action_type", "status"],
)


def _normalize_path(request: Request) -> str:
    route = request.scope.get("route")
    if route is not None and hasattr(route, "path"):
        return str(route.path)
    return request.url.path


_HEAVY_CRYPTO_OR_PROBE_PATHS = frozenset(
    {
        "/api/v1/health/ready",
        "/api/v1/auth/login",
        "/api/v1/auth/register",
        "/api/v1/auth/reset-password",
    }
)


class PrometheusMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        start = time.perf_counter()
        response = await call_next(request)
        elapsed = time.perf_counter() - start
        path = _normalize_path(request)
        if path != "/metrics":
            slow_threshold_s = 2.0 if path in _HEAVY_CRYPTO_OR_PROBE_PATHS else 0.5
            if elapsed > slow_threshold_s:
                logger.warning(
                    "Slow HTTP request (%.1fms): %s %s", elapsed * 1000, request.method, path
                )
            HTTP_REQUESTS_TOTAL.labels(
                method=request.method,
                path=path,
                status=str(response.status_code),
            ).inc()
            HTTP_REQUEST_DURATION_SECONDS.labels(
                method=request.method,
                path=path,
            ).observe(elapsed)
        return response


def metrics_endpoint() -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
