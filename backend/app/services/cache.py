import hashlib
import importlib
import json
import logging
import threading
import time
from typing import Any

from pydantic import BaseModel

from app.core.config import get_settings
from app.services.redis import get_redis_client

logger = logging.getLogger(__name__)

_LOCAL_ONLY_PREFIXES = ("kms:",)
_ORG_VERSION_TTL_SECONDS = 86400
_USER_VERSION_TTL_SECONDS = 120


def _encode_value(value: Any) -> dict[str, Any]:
    if isinstance(value, BaseModel):
        cls = type(value)
        return {
            "__t": "pyd",
            "cls": f"{cls.__module__}:{cls.__qualname__}",
            "d": value.model_dump(mode="json"),
        }
    if isinstance(value, list):
        return {"__t": "list", "items": [_encode_value(item) for item in value]}
    if isinstance(value, (dict, str, int, float, bool)) or value is None:
        return {"__t": "raw", "d": value}
    raise TypeError(f"Unsupported cache value type for Redis serialization: {type(value).__name__}")


def _resolve_schema_class(qual: str) -> type[BaseModel]:
    mod_name, cls_name = qual.split(":", 1)
    if not mod_name.startswith("app.schemas.") or "." in cls_name:
        raise ValueError(f"Disallowed cached schema class: {qual}")
    mod = importlib.import_module(mod_name)
    cls = getattr(mod, cls_name)
    if not isinstance(cls, type) or not issubclass(cls, BaseModel):
        raise TypeError(f"Resolved class is not a Pydantic BaseModel: {qual}")
    return cls


def _decode_value(node: Any) -> Any:
    if not isinstance(node, dict):
        return node
    kind = node.get("__t")
    if kind == "pyd":
        cls = _resolve_schema_class(node["cls"])
        return cls.model_validate(node["d"])
    if kind == "list":
        return [_decode_value(item) for item in node["items"]]
    if kind == "raw":
        return node["d"]
    return node


class TTLCache:
    """Thread-safe in-memory TTL cache with prefix invalidation."""

    def __init__(self) -> None:
        self._store: dict[str, tuple[float, Any]] = {}
        self._lock = threading.Lock()

    def get(self, key: str) -> Any | None:
        now = time.monotonic()
        with self._lock:
            entry = self._store.get(key)
            if not entry:
                return None
            expires_at, value = entry
            if now > expires_at:
                del self._store[key]
                return None
            return value

    def set(self, key: str, value: Any, ttl_seconds: float = 30.0) -> Any:
        expires_at = time.monotonic() + ttl_seconds
        with self._lock:
            self._store[key] = (expires_at, value)
        return value

    def invalidate_prefix(self, prefix: str) -> None:
        with self._lock:
            keys = [k for k in self._store if k.startswith(prefix)]
            for k in keys:
                del self._store[k]

    def delete(self, key: str) -> None:
        with self._lock:
            self._store.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._store.clear()


class HybridCache:
    """Distributed Upstash Redis cache with local in-memory fallback.

    - ``kms:*`` stays strictly in-process so decrypted plaintext secrets never leave memory.
    - ``user_auth:*`` keeps SQLAlchemy ORM objects in-process while syncing revocation
      versions via Redis so multi-worker password/role changes take effect immediately.
    - ``org:{org_id}:*`` and ``idem:*`` are stored in Upstash Redis with O(1) versioned
      organization invalidation (no ``KEYS``/``SCAN``) and fail-open local fallback.
    """

    def __init__(self) -> None:
        self._local = TTLCache()

    def _prefix(self) -> str:
        return get_settings().REDIS_KEY_PREFIX

    def _redis_key(self, key: str) -> str:
        return f"{self._prefix()}:cache:{key}"

    def _org_ver_key(self, org_id: Any) -> str:
        return f"{self._prefix()}:org_ver:{org_id}"

    def _user_ver_key(self, user_id: str) -> str:
        return f"{self._prefix()}:user_ver:{user_id}"

    @staticmethod
    def _extract_org_id(key: str) -> str | None:
        if not key.startswith("org:"):
            return None
        parts = key.split(":", 2)
        return parts[1] if len(parts) >= 2 and parts[1] else None

    @staticmethod
    def _extract_user_id(key: str) -> str | None:
        if not key.startswith("user_auth:"):
            return None
        return key.split(":", 1)[1] or None

    def get(self, key: str) -> Any | None:
        if key.startswith(_LOCAL_ONLY_PREFIXES):
            return self._local.get(key)

        user_id = self._extract_user_id(key)
        if user_id is not None:
            entry = self._local.get(key)
            if entry is None:
                return None
            cached_ver, user_obj = entry
            client = get_redis_client()
            if client is not None:
                try:
                    remote_ver = int(client.get(self._user_ver_key(user_id)) or 0)
                    if remote_ver != cached_ver:
                        self._local.delete(key)
                        return None
                except Exception as exc:
                    logger.warning("Redis user_ver check failed (failing open): %s", exc)
            return user_obj

        client = get_redis_client()
        if client is not None:
            org_id = self._extract_org_id(key)
            try:
                if org_id is not None:
                    pipe = client.pipeline()
                    pipe.get(self._org_ver_key(org_id))
                    pipe.get(self._redis_key(key))
                    ver_raw, raw = pipe.exec()
                    if raw is None:
                        return None
                    envelope = json.loads(raw)
                    expected_ver = int(ver_raw or 0)
                    if int(envelope.get("v", -1)) != expected_ver:
                        return None
                    return _decode_value(envelope["p"])

                raw = client.get(self._redis_key(key))
                if raw is None:
                    return None
                envelope = json.loads(raw)
                return _decode_value(envelope["p"])
            except Exception as exc:
                logger.warning("Redis cache get failed for %s (using local fallback): %s", key, exc)

        return self._local.get(key)

    def set(self, key: str, value: Any, ttl_seconds: float = 30.0) -> Any:
        if key.startswith(_LOCAL_ONLY_PREFIXES):
            return self._local.set(key, value, ttl_seconds=ttl_seconds)

        user_id = self._extract_user_id(key)
        if user_id is not None:
            ver = 0
            client = get_redis_client()
            if client is not None:
                try:
                    ver = int(client.get(self._user_ver_key(user_id)) or 0)
                except Exception as exc:
                    logger.warning("Redis user_ver read failed: %s", exc)
            self._local.set(key, (ver, value), ttl_seconds=ttl_seconds)
            return value

        client = get_redis_client()
        if client is not None:
            try:
                encoded = _encode_value(value)
                ttl_ms = max(1, int(round(ttl_seconds * 1000)))
                org_id = self._extract_org_id(key)
                if org_id is not None:
                    ver = int(client.get(self._org_ver_key(org_id)) or 0)
                    payload = json.dumps({"v": ver, "p": encoded})
                else:
                    payload = json.dumps({"p": encoded})
                client.set(self._redis_key(key), payload, px=ttl_ms)
                return value
            except Exception as exc:
                logger.warning("Redis cache set failed for %s (using local fallback): %s", key, exc)

        return self._local.set(key, value, ttl_seconds=ttl_seconds)

    def invalidate_prefix(self, prefix: str) -> None:
        self._local.invalidate_prefix(prefix)
        org_id = self._extract_org_id(prefix)
        if org_id is not None:
            client = get_redis_client()
            if client is not None:
                try:
                    ver_key = self._org_ver_key(org_id)
                    pipe = client.pipeline()
                    pipe.incr(ver_key)
                    pipe.expire(ver_key, _ORG_VERSION_TTL_SECONDS)
                    pipe.exec()
                except Exception as exc:
                    logger.warning("Redis org cache invalidation failed for %s: %s", org_id, exc)

    def delete(self, key: str) -> None:
        self._local.delete(key)
        client = get_redis_client()
        if client is None:
            return
        user_id = self._extract_user_id(key)
        try:
            if user_id is not None:
                ver_key = self._user_ver_key(user_id)
                pipe = client.pipeline()
                pipe.incr(ver_key)
                pipe.expire(ver_key, _USER_VERSION_TTL_SECONDS)
                pipe.exec()
            else:
                client.delete(self._redis_key(key))
        except Exception as exc:
            logger.warning("Redis cache delete failed for %s: %s", key, exc)

    def clear(self) -> None:
        self._local.clear()


api_cache = HybridCache()


def invalidate_org_cache(org_id: Any) -> None:
    """Invalidate all cached read responses and summaries for an organization."""
    api_cache.invalidate_prefix(f"org:{org_id}:")


def hash_cache_key(*parts: Any) -> str:
    raw = "|".join(str(p) for p in parts)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]
