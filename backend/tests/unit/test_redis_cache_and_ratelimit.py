import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from limits import parse
from limits.storage import storage_from_string
from limits.strategies import FixedWindowRateLimiter

from app.core.middleware import UpstashRestStorage
from app.models.remediation_policy import PolicyMode
from app.schemas.dashboard import DashboardOverviewResponse
from app.schemas.findings import FindingSummaryBucket
from app.schemas.policies import PolicyResponse
from app.services import cache as cache_module
from app.services.cache import HybridCache


class _FakePipeline:
    def __init__(self, client: "_FakeRedis") -> None:
        self._client = client
        self._ops: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []

    def get(self, key: str) -> "_FakePipeline":
        self._ops.append(("get", (key,), {}))
        return self

    def incr(self, key: str) -> "_FakePipeline":
        self._ops.append(("incr", (key,), {}))
        return self

    def expire(self, key: str, ttl: int) -> "_FakePipeline":
        self._ops.append(("expire", (key, ttl), {}))
        return self

    def exec(self) -> list[Any]:
        return [getattr(self._client, op)(*args, **kwargs) for op, args, kwargs in self._ops]


class _FakeRedis:
    def __init__(self) -> None:
        self.store: dict[str, Any] = {}
        self.ttls: dict[str, int] = {}

    def get(self, key: str) -> Any:
        return self.store.get(key)

    def set(self, key: str, value: Any, ex: int | None = None, px: int | None = None) -> bool:
        self.store[key] = value
        if ex is not None:
            self.ttls[key] = ex
        elif px is not None:
            self.ttls[key] = max(1, px // 1000)
        return True

    def incr(self, key: str) -> int:
        val = int(self.store.get(key) or 0) + 1
        self.store[key] = str(val)
        return val

    def expire(self, key: str, ttl: int) -> bool:
        self.ttls[key] = ttl
        return True

    def ttl(self, key: str) -> int:
        return self.ttls.get(key, -1)

    def delete(self, *keys: str) -> int:
        removed = 0
        for key in keys:
            if key in self.store:
                del self.store[key]
                self.ttls.pop(key, None)
                removed += 1
        return removed

    def ping(self) -> str:
        return "PONG"

    def eval(self, _script: str, keys: list[str], args: list[str]) -> int:
        key = keys[0]
        amount = int(args[0])
        expiry = int(args[1])
        current = int(self.store.get(key) or 0) + amount
        self.store[key] = str(current)
        if current == amount:
            self.ttls[key] = expiry
        return current

    def pipeline(self) -> _FakePipeline:
        return _FakePipeline(self)


def test_hybrid_cache_roundtrips_pydantic_and_invalidates_org(monkeypatch) -> None:
    fake = _FakeRedis()
    monkeypatch.setattr(cache_module, "get_redis_client", lambda: fake)

    hc = HybridCache()
    org_id = uuid.uuid4()
    overview = DashboardOverviewResponse(
        total_monthly_waste_usd=Decimal("42.50"),
        savings_realized_usd=Decimal("10.00"),
        open_findings_count=3,
        pending_approvals_count=1,
        connected_accounts_count=1,
        trends=[],
        by_resource_type=[
            FindingSummaryBucket(
                key="ebs_volume",
                count=3,
                monthly_savings_usd=Decimal("42.50"),
            )
        ],
        by_region=[],
        by_account=[],
    )

    key = f"org:{org_id}:overview:all"
    hc.set(key, overview, ttl_seconds=20.0)
    cached = hc.get(key)
    assert isinstance(cached, DashboardOverviewResponse)
    assert cached.open_findings_count == 3
    assert cached.total_monthly_waste_usd == Decimal("42.50")

    now = datetime.now(UTC)
    policies_key = f"org:{org_id}:policies"
    hc.set(
        policies_key,
        [
            PolicyResponse(
                id=uuid.uuid4(),
                org_id=org_id,
                action_type="delete_unattached_ebs",
                mode=PolicyMode.NOTIFY,
                grace_period_days=7,
                min_consecutive_scans=2,
                allow_medium_high_auto=False,
                max_actions_per_run=5,
                max_savings_per_run_usd=Decimal("500.00"),
                excluded_tags={"costguard:ignore": "true"},
                excluded_resource_ids=[],
                scoped_owners=[],
                notify_owner_before_auto=True,
                created_at=now,
                updated_at=now,
            )
        ],
        ttl_seconds=20.0,
    )
    cached_policies = hc.get(policies_key)
    assert isinstance(cached_policies, list) and len(cached_policies) == 1
    assert isinstance(cached_policies[0], PolicyResponse)

    # Versioned org invalidation makes prior keys miss without SCAN/KEYS
    hc.invalidate_prefix(f"org:{org_id}:")
    assert hc.get(key) is None
    assert hc.get(policies_key) is None


def test_hybrid_cache_keeps_kms_local_and_syncs_user_revocation(monkeypatch) -> None:
    fake = _FakeRedis()
    monkeypatch.setattr(cache_module, "get_redis_client", lambda: fake)

    worker_a = HybridCache()
    worker_b = HybridCache()

    worker_a.set("kms:abc", "secret-plaintext", ttl_seconds=300.0)
    assert fake.store == {}
    assert worker_a.get("kms:abc") == "secret-plaintext"

    sentinel_user = object()
    user_id = str(uuid.uuid4())
    worker_a.set(f"user_auth:{user_id}", sentinel_user, ttl_seconds=45.0)
    worker_b.set(f"user_auth:{user_id}", sentinel_user, ttl_seconds=45.0)
    assert worker_b.get(f"user_auth:{user_id}") is sentinel_user

    # Deleting on worker A bumps user_ver in Redis, invalidating worker B's local cache
    worker_a.delete(f"user_auth:{user_id}")
    assert worker_a.get(f"user_auth:{user_id}") is None
    assert worker_b.get(f"user_auth:{user_id}") is None


def test_upstash_rest_storage_rate_limiting(monkeypatch) -> None:
    fake = _FakeRedis()
    monkeypatch.setattr("app.core.middleware.get_redis_client", lambda: fake)
    monkeypatch.setattr("app.core.middleware.redis_ping", lambda: True)

    storage = storage_from_string("upstash://")
    assert isinstance(storage, UpstashRestStorage)
    assert storage.check() is True

    limiter = FixedWindowRateLimiter(storage)
    limit = parse("2/minute")
    assert limiter.hit(limit, "127.0.0.1") is True
    assert limiter.hit(limit, "127.0.0.1") is True
    assert limiter.hit(limit, "127.0.0.1") is False

    storage.clear(limit.key_for("127.0.0.1"))
    assert limiter.hit(limit, "127.0.0.1") is True
