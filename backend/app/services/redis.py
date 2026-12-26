import logging
import threading

from upstash_redis import Redis

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_lock = threading.Lock()
_client: Redis | None = None
_client_signature: tuple[str | None, str | None, str, bool] | None = None


def is_redis_configured() -> bool:
    """Return True when Upstash Redis REST credentials are configured and active."""
    settings = get_settings()
    if settings.ENVIRONMENT == "test" or not settings.REDIS_ENABLED:
        return False
    return bool(settings.UPSTASH_REDIS_REST_URL and settings.UPSTASH_REDIS_REST_TOKEN)


def get_redis_client() -> Redis | None:
    """Return a shared Upstash Redis REST client, or None when disabled/unconfigured."""
    global _client, _client_signature

    settings = get_settings()
    if settings.ENVIRONMENT == "test" or not settings.REDIS_ENABLED:
        return None

    url = settings.UPSTASH_REDIS_REST_URL
    token = settings.UPSTASH_REDIS_REST_TOKEN
    if not url or not token:
        return None

    sig = (url, token, settings.ENVIRONMENT, settings.REDIS_ENABLED)
    with _lock:
        if _client is not None and _client_signature == sig:
            return _client
        _client = Redis(
            url=url,
            token=token,
            rest_retries=1,
            rest_retry_interval=0.5,
        )
        _client_signature = sig
        return _client


def reset_redis_client() -> None:
    """Clear the cached Redis client instance (primarily for tests)."""
    global _client, _client_signature
    with _lock:
        _client = None
        _client_signature = None


def redis_ping() -> bool:
    """Check Upstash Redis connectivity over REST; returns False on failure."""
    client = get_redis_client()
    if client is None:
        return False
    try:
        return str(client.ping()).upper() == "PONG"
    except Exception as exc:
        logger.warning("Upstash Redis ping failed: %s", exc)
        return False
