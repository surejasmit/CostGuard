import time
import uuid

import httpx
from fastapi import Request
from limits.storage import Storage
from slowapi import Limiter
from slowapi.util import get_remote_address
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

from app.services.redis import get_redis_client, is_redis_configured, redis_ping

_INCR_EXPIRE_LUA = """
local current = redis.call("INCRBY", KEYS[1], ARGV[1])
if current == tonumber(ARGV[1]) then
  redis.call("EXPIRE", KEYS[1], ARGV[2])
end
return current
""".strip()


class UpstashRestStorage(Storage):
    """``limits`` storage backend backed by Upstash Redis REST API."""

    STORAGE_SCHEME = ["upstash"]

    def __init__(
        self,
        uri: str | None = None,
        key_prefix: str = "costguard:ratelimit",
        wrap_exceptions: bool = False,
        **options: float | str | bool,
    ) -> None:
        self.key_prefix = key_prefix
        super().__init__(uri, wrap_exceptions=wrap_exceptions, **options)

    @property
    def base_exceptions(self) -> type[Exception] | tuple[type[Exception], ...]:
        return (httpx.HTTPError, RuntimeError, ValueError, TypeError)

    def _prefixed_key(self, key: str) -> str:
        return f"{self.key_prefix}:{key}"

    def _require_client(self):
        client = get_redis_client()
        if client is None:
            raise RuntimeError("Upstash Redis client is not configured")
        return client

    def incr(self, key: str, expiry: int, amount: int = 1) -> int:
        client = self._require_client()
        res = client.eval(
            _INCR_EXPIRE_LUA,
            keys=[self._prefixed_key(key)],
            args=[str(amount), str(max(1, int(expiry)))],
        )
        return int(res)

    def get(self, key: str) -> int:
        client = self._require_client()
        val = client.get(self._prefixed_key(key))
        return int(val or 0)

    def get_expiry(self, key: str) -> float:
        client = self._require_client()
        ttl = int(client.ttl(self._prefixed_key(key)) or 0)
        return max(ttl, 0) + time.time()

    def clear(self, key: str) -> None:
        client = self._require_client()
        client.delete(self._prefixed_key(key))

    def check(self) -> bool:
        return redis_ping()

    def reset(self) -> int | None:
        return 0


def create_limiter() -> Limiter:
    """Create the FastAPI rate limiter backed by Upstash Redis when configured."""
    if is_redis_configured():
        return Limiter(
            key_func=get_remote_address,
            storage_uri="upstash://",
            in_memory_fallback_enabled=True,
            swallow_errors=True,
        )
    return Limiter(key_func=get_remote_address)


limiter = create_limiter()


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach standard security headers and a request correlation ID."""

    async def dispatch(self, request: Request, call_next) -> Response:
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        response.headers["Cache-Control"] = "no-store"
        if request.url.scheme == "https":
            response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
        return response
