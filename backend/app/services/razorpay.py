import hashlib
import hmac
import logging
from typing import Any

import httpx
from fastapi import HTTPException, status

from app.core.config import Settings, get_settings
from app.models.organization import PlanTier

logger = logging.getLogger(__name__)

_RAZORPAY_API_BASE = "https://api.razorpay.com/v1"

PLAN_PRICING: dict[PlanTier, dict[str, int]] = {
    PlanTier.STARTER: {
        "monthly_inr": 0,
        "annual_inr_per_month": 0,
        "annual_inr_total": 0,
        "monthly_usd": 0,
        "annual_usd_per_month": 0,
        "annual_usd_total": 0,
    },
    PlanTier.GROWTH: {
        "monthly_inr": 4100,
        "annual_inr_per_month": 3299,
        "annual_inr_total": 39588,
        "monthly_usd": 49,
        "annual_usd_per_month": 39,
        "annual_usd_total": 468,
    },
    PlanTier.TEAM: {
        "monthly_inr": 12500,
        "annual_inr_per_month": 9999,
        "annual_inr_total": 119988,
        "monthly_usd": 149,
        "annual_usd_per_month": 119,
        "annual_usd_total": 1428,
    },
}


def get_razorpay_credentials(settings: Settings | None = None) -> tuple[str, str]:
    cfg = settings or get_settings()
    key_id = (cfg.RAZORPAY_KEY_ID or "").strip()
    key_secret = (cfg.RAZORPAY_KEY_SECRET or "").strip()
    if not key_id or not key_secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Razorpay billing is not configured on this server yet.",
        )
    if cfg.RAZORPAY_TEST_MODE_ONLY and not key_id.startswith("rzp_test_"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only Razorpay Test Mode keys (rzp_test_*) are permitted in this environment.",
        )
    return key_id, key_secret


def build_plan_id_lookup(settings: Settings | None = None) -> dict[tuple[str, str, str], str]:
    cfg = settings or get_settings()
    raw: dict[tuple[str, str, str], str | None] = {
        ("growth", "monthly", "INR"): cfg.RAZORPAY_PLAN_ID_GROWTH_MONTHLY_INR,
        ("growth", "annual", "INR"): cfg.RAZORPAY_PLAN_ID_GROWTH_ANNUAL_INR,
        ("team", "monthly", "INR"): cfg.RAZORPAY_PLAN_ID_TEAM_MONTHLY_INR,
        ("team", "annual", "INR"): cfg.RAZORPAY_PLAN_ID_TEAM_ANNUAL_INR,
        ("growth", "monthly", "USD"): cfg.RAZORPAY_PLAN_ID_GROWTH_MONTHLY_USD,
        ("growth", "annual", "USD"): cfg.RAZORPAY_PLAN_ID_GROWTH_ANNUAL_USD,
        ("team", "monthly", "USD"): cfg.RAZORPAY_PLAN_ID_TEAM_MONTHLY_USD,
        ("team", "annual", "USD"): cfg.RAZORPAY_PLAN_ID_TEAM_ANNUAL_USD,
    }
    return {k: v.strip() for k, v in raw.items() if v and v.strip()}


def resolve_plan_from_razorpay_id(
    razorpay_plan_id: str | None, settings: Settings | None = None
) -> tuple[PlanTier, str, str] | None:
    if not razorpay_plan_id:
        return None
    target = razorpay_plan_id.strip()
    for (tier_str, cycle, currency), pid in build_plan_id_lookup(settings).items():
        if pid == target:
            return PlanTier(tier_str), cycle, currency
    return None


def verify_checkout_signature(
    *,
    payment_id: str,
    subscription_id: str,
    signature: str,
    key_secret: str,
) -> bool:
    payload = f"{payment_id}|{subscription_id}".encode()
    expected = hmac.new(key_secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature.strip())


def verify_webhook_signature(*, raw_body: bytes, signature: str | None, webhook_secret: str) -> bool:
    if not signature:
        return False
    expected = hmac.new(webhook_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature.strip())


class RazorpayClient:
    """Thin Razorpay Subscriptions REST client over HTTPS Basic Auth."""

    def create_subscription(
        self,
        *,
        plan_id: str,
        total_count: int,
        notes: dict[str, str],
    ) -> dict[str, Any]:
        key_id, key_secret = get_razorpay_credentials()
        resp = httpx.post(
            f"{_RAZORPAY_API_BASE}/subscriptions",
            auth=(key_id, key_secret),
            json={
                "plan_id": plan_id,
                "total_count": total_count,
                "quantity": 1,
                "customer_notify": 1,
                "notes": notes,
            },
            timeout=12.0,
        )
        if resp.status_code >= 400:
            logger.warning("Razorpay create_subscription failed (%s): %s", resp.status_code, resp.text)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Unable to create Razorpay subscription. Check plan configuration.",
            )
        return resp.json()

    def fetch_subscription(self, *, subscription_id: str) -> dict[str, Any]:
        key_id, key_secret = get_razorpay_credentials()
        resp = httpx.get(
            f"{_RAZORPAY_API_BASE}/subscriptions/{subscription_id}",
            auth=(key_id, key_secret),
            timeout=12.0,
        )
        if resp.status_code >= 400:
            logger.warning(
                "Razorpay fetch_subscription failed for %s (%s): %s",
                subscription_id,
                resp.status_code,
                resp.text,
            )
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Unable to fetch subscription status from Razorpay.",
            )
        return resp.json()

    def cancel_subscription(
        self, *, subscription_id: str, cancel_at_cycle_end: bool = True
    ) -> dict[str, Any]:
        key_id, key_secret = get_razorpay_credentials()
        resp = httpx.post(
            f"{_RAZORPAY_API_BASE}/subscriptions/{subscription_id}/cancel",
            auth=(key_id, key_secret),
            json={"cancel_at_cycle_end": 1 if cancel_at_cycle_end else 0},
            timeout=12.0,
        )
        if resp.status_code >= 400:
            logger.warning(
                "Razorpay cancel_subscription failed for %s (%s): %s",
                subscription_id,
                resp.status_code,
                resp.text,
            )
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Unable to cancel subscription with Razorpay.",
            )
        return resp.json()
