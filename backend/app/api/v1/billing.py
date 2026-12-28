import json
import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.billing import BillingSupportQuery, BillingWebhookEvent
from app.models.organization import Organization, PlanTier
from app.models.user import User, UserRole
from app.schemas.billing import (
    BillingPlanCatalogItem,
    BillingStatusResponse,
    BillingSupportQueryItem,
    CancelSubscriptionResponse,
    CreateBillingSupportQueryRequest,
    CreateSubscriptionRequest,
    CreateSubscriptionResponse,
    SyncSubscriptionResponse,
    VerifyPaymentRequest,
    VerifyPaymentResponse,
)
from app.services.audit import record_audit_event
from app.services.auth_emails import render_billing_support_email, send_billing_support_email
from app.services.cache import invalidate_org_cache
from app.services.entitlements import (
    PLAN_DEFINITIONS,
    Feature,
    count_active_aws_accounts,
    count_connected_aws_accounts,
    get_org_entitlements,
)
from app.services.plans import SUBSCRIPTION_GRACE_DAYS
from app.services.razorpay import (
    PLAN_PRICING,
    RazorpayClient,
    build_plan_id_lookup,
    get_razorpay_credentials,
    resolve_plan_from_razorpay_id,
    verify_checkout_signature,
    verify_webhook_signature,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/billing", tags=["billing"])


def get_razorpay_client() -> RazorpayClient:
    return RazorpayClient()


def _ts_to_dt(raw: Any) -> datetime | None:
    if raw is None:
        return None
    try:
        return datetime.fromtimestamp(int(raw), tz=UTC)
    except (TypeError, ValueError, OSError):
        return None


def _ensure_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def _activate_subscription_for_org(
    *,
    org: Organization,
    sub_id: str,
    rzp_plan_id: str,
    period_end: datetime | None,
    rzp: RazorpayClient,
    settings: Settings,
) -> tuple[PlanTier, str]:
    resolved = resolve_plan_from_razorpay_id(rzp_plan_id, settings)
    if not resolved:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unrecognized Razorpay plan_id '{rzp_plan_id}'",
        )
    tier, cycle, _currency = resolved

    old_sub_id = org.razorpay_subscription_id
    if (
        old_sub_id
        and old_sub_id != sub_id
        and org.subscription_status in {"active", "authenticated", "pending", "cancelled"}
    ):
        try:
            rzp.cancel_subscription(subscription_id=old_sub_id, cancel_at_cycle_end=False)
        except HTTPException:
            logger.warning("Failed cancelling replaced subscription %s", old_sub_id)

    org.plan = tier.value
    org.billing_cycle = cycle
    org.razorpay_plan_id = rzp_plan_id
    org.razorpay_subscription_id = sub_id
    if org.pending_razorpay_subscription_id == sub_id:
        org.pending_razorpay_subscription_id = None
    org.subscription_status = "active"
    org.grace_period_ends_at = None
    if period_end is not None:
        org.current_period_end = period_end
    return tier, cycle


def _build_plan_catalog(settings: Settings) -> list[BillingPlanCatalogItem]:
    plan_map = build_plan_id_lookup(settings)
    catalog: list[BillingPlanCatalogItem] = []
    for tier in (PlanTier.STARTER, PlanTier.GROWTH, PlanTier.TEAM):
        prices = PLAN_PRICING[tier]
        pdef = PLAN_DEFINITIONS[tier]
        inr_ok = tier == PlanTier.STARTER or any(
            (tier.value, c, "INR") in plan_map for c in ("monthly", "annual")
        )
        usd_ok = tier == PlanTier.STARTER or any(
            (tier.value, c, "USD") in plan_map for c in ("monthly", "annual")
        )
        catalog.append(
            BillingPlanCatalogItem(
                plan=tier.value,
                label=pdef.label,
                max_aws_accounts=pdef.max_aws_accounts,
                bullets=list(pdef.bullets),
                monthly_inr=prices["monthly_inr"],
                annual_inr_per_month=prices["annual_inr_per_month"],
                annual_inr_total=prices["annual_inr_total"],
                monthly_usd=prices["monthly_usd"],
                annual_usd_per_month=prices["annual_usd_per_month"],
                annual_usd_total=prices["annual_usd_total"],
                inr_configured=inr_ok,
                usd_configured=usd_ok,
            )
        )
    return catalog


@router.get("/plans", response_model=list[BillingPlanCatalogItem])
def get_public_plans() -> list[BillingPlanCatalogItem]:
    """Return canonical plan definitions and configured checkout availability."""
    return _build_plan_catalog(get_settings())


@router.get("", response_model=BillingStatusResponse)
def get_billing_status(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BillingStatusResponse:
    settings = get_settings()
    org, plan_def = get_org_entitlements(db, current_user.org_id)
    accounts_used = count_connected_aws_accounts(db, org.id)

    razorpay_configured = bool(
        (settings.RAZORPAY_KEY_ID or "").strip()
        and (settings.RAZORPAY_KEY_SECRET or "").strip()
        and (
            not settings.RAZORPAY_TEST_MODE_ONLY
            or (settings.RAZORPAY_KEY_ID or "").strip().startswith("rzp_test_")
        )
    )

    return BillingStatusResponse(
        org_id=str(org.id),
        effective_plan=plan_def.tier.value,
        stored_plan=org.plan,
        plan_label=plan_def.label,
        subscription_status=org.subscription_status,
        billing_cycle=org.billing_cycle,
        razorpay_subscription_id=org.razorpay_subscription_id,
        current_period_end=org.current_period_end,
        grace_period_ends_at=org.grace_period_ends_at,
        accounts_used=accounts_used,
        account_limit=plan_def.max_aws_accounts,
        features={f.value: (f in plan_def.features) for f in Feature},
        razorpay_configured=razorpay_configured,
        test_mode_only=settings.RAZORPAY_TEST_MODE_ONLY,
        is_owner=current_user.role == UserRole.OWNER,
        support_email=settings.BILLING_SUPPORT_EMAIL,
        plans=_build_plan_catalog(settings),
    )


@router.post("/subscriptions", response_model=CreateSubscriptionResponse, status_code=201)
def create_subscription(
    payload: CreateSubscriptionRequest,
    current_user: User = Depends(require_roles(UserRole.OWNER)),
    db: Session = Depends(get_db),
    rzp: RazorpayClient = Depends(get_razorpay_client),
) -> CreateSubscriptionResponse:
    """Create a Razorpay subscription without changing the organization's active plan."""
    settings = get_settings()
    key_id, _ = get_razorpay_credentials(settings)

    plan_lookup = build_plan_id_lookup(settings)
    rzp_plan_id = plan_lookup.get((payload.plan, payload.billing_cycle, payload.currency))
    if not rzp_plan_id:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                f"Razorpay Plan ID for {payload.plan} ({payload.billing_cycle}, "
                f"{payload.currency}) is not configured yet."
            ),
        )

    org = db.scalar(
        select(Organization).where(Organization.id == current_user.org_id).with_for_update()
    )
    if not org:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")

    if (
        org.subscription_status == "active"
        and org.plan == payload.plan
        and org.billing_cycle == payload.billing_cycle
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Your workspace already has an active subscription on this plan and billing cycle.",
        )

    target_tier = PlanTier(payload.plan)
    target_limit = PLAN_DEFINITIONS[target_tier].max_aws_accounts
    if target_limit is not None:
        used_accounts = count_active_aws_accounts(db, org.id)
        if used_accounts > target_limit:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"{PLAN_DEFINITIONS[target_tier].label} allows up to {target_limit} connected "
                    f"AWS accounts ({used_accounts} currently connected). Disconnect excess "
                    "accounts before downgrading."
                ),
            )

    sub_data = rzp.create_subscription(
        plan_id=rzp_plan_id,
        total_count=120 if payload.billing_cycle == "monthly" else 10,
        notes={
            "org_id": str(org.id),
            "requested_by_user_id": str(current_user.id),
            "plan": payload.plan,
            "billing_cycle": payload.billing_cycle,
            "currency": payload.currency,
        },
    )
    sub_id = str(sub_data["id"])

    # If an earlier unpaid subscription existed, cancel it cleanly; never disturb an active paid plan.
    if org.subscription_status in {"free", "created", "expired"}:
        if org.razorpay_subscription_id and org.subscription_status == "created":
            try:
                rzp.cancel_subscription(
                    subscription_id=org.razorpay_subscription_id,
                    cancel_at_cycle_end=False,
                )
            except HTTPException:
                logger.info("Skipping cleanup cancel on stale subscription %s", org.razorpay_subscription_id)
        org.razorpay_subscription_id = sub_id
        org.subscription_status = "created"
    else:
        if org.pending_razorpay_subscription_id and org.pending_razorpay_subscription_id != sub_id:
            try:
                rzp.cancel_subscription(
                    subscription_id=org.pending_razorpay_subscription_id,
                    cancel_at_cycle_end=False,
                )
            except HTTPException:
                pass
        org.pending_razorpay_subscription_id = sub_id

    record_audit_event(
        db,
        org_id=org.id,
        actor_user_id=current_user.id,
        action="billing.subscription_created",
        target_type="organization",
        target_id=str(org.id),
        details={
            "subscription_id": sub_id,
            "razorpay_plan_id": rzp_plan_id,
            "currency": payload.currency,
        },
    )
    db.commit()

    tier = PlanTier(payload.plan)
    pricing = PLAN_PRICING[tier]
    if payload.currency == "USD":
        amount_major = (
            pricing["monthly_usd"]
            if payload.billing_cycle == "monthly"
            else pricing["annual_usd_total"]
        )
    else:
        amount_major = (
            pricing["monthly_inr"]
            if payload.billing_cycle == "monthly"
            else pricing["annual_inr_total"]
        )

    return CreateSubscriptionResponse(
        subscription_id=sub_id,
        key_id=key_id,
        plan=payload.plan,
        billing_cycle=payload.billing_cycle,
        currency=payload.currency,
        amount_minor=amount_major * 100,
        org_name=org.name,
        customer_email=current_user.email,
        customer_name=current_user.full_name,
        description=f"CostGuard {PLAN_DEFINITIONS[tier].label} ({payload.billing_cycle})",
    )


@router.post("/verify", response_model=VerifyPaymentResponse)
def verify_subscription_payment(
    payload: VerifyPaymentRequest,
    current_user: User = Depends(require_roles(UserRole.OWNER)),
    db: Session = Depends(get_db),
) -> VerifyPaymentResponse:
    """Verify Checkout HMAC signature; plan activation occurs strictly via webhook."""
    _, key_secret = get_razorpay_credentials()
    org = db.get(Organization, current_user.org_id)
    if not org:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")

    if payload.razorpay_subscription_id not in {
        org.razorpay_subscription_id,
        org.pending_razorpay_subscription_id,
    }:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Subscription does not belong to your organization.",
        )

    if not verify_checkout_signature(
        payment_id=payload.razorpay_payment_id,
        subscription_id=payload.razorpay_subscription_id,
        signature=payload.razorpay_signature,
        key_secret=key_secret,
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid Razorpay payment signature.",
        )

    record_audit_event(
        db,
        org_id=org.id,
        actor_user_id=current_user.id,
        action="billing.checkout_verified_processing",
        target_type="organization",
        target_id=str(org.id),
        details={
            "subscription_id": payload.razorpay_subscription_id,
            "payment_id": payload.razorpay_payment_id,
        },
    )
    db.commit()

    return VerifyPaymentResponse(
        status="processing",
        message="Payment received. Unlocking plan features as soon as Razorpay confirms charge...",
    )


@router.post("/sync", response_model=SyncSubscriptionResponse)
def sync_subscription_status(
    current_user: User = Depends(require_roles(UserRole.OWNER)),
    db: Session = Depends(get_db),
    rzp: RazorpayClient = Depends(get_razorpay_client),
) -> SyncSubscriptionResponse:
    """Reconcile the workspace subscription directly with Razorpay API if webhook was delayed."""
    settings = get_settings()
    org = db.scalar(
        select(Organization).where(Organization.id == current_user.org_id).with_for_update()
    )
    if not org:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")

    sub_id = org.pending_razorpay_subscription_id or org.razorpay_subscription_id
    if not sub_id:
        _, plan_def = get_org_entitlements(db, org.id)
        return SyncSubscriptionResponse(
            status=org.subscription_status,
            effective_plan=plan_def.tier.value,
            plan_label=plan_def.label,
            unlocked=False,
            message="No Razorpay subscription is linked to this workspace yet.",
        )

    sub_data = rzp.fetch_subscription(subscription_id=sub_id)
    remote_status = str(sub_data.get("status") or "").lower()
    paid_count = int(sub_data.get("paid_count") or 0)
    rzp_plan_id = str(sub_data.get("plan_id") or "")

    unlocked = False
    if remote_status == "active" and paid_count >= 1 and rzp_plan_id:
        period_end = _ts_to_dt(sub_data.get("current_end") or sub_data.get("charge_at"))
        tier, _cycle = _activate_subscription_for_org(
            org=org,
            sub_id=sub_id,
            rzp_plan_id=rzp_plan_id,
            period_end=period_end,
            rzp=rzp,
            settings=settings,
        )
        record_audit_event(
            db,
            org_id=org.id,
            actor_user_id=current_user.id,
            action="billing.subscription_synced",
            target_type="organization",
            target_id=str(org.id),
            details={"subscription_id": sub_id, "plan": tier.value, "paid_count": paid_count},
        )
        db.commit()
        invalidate_org_cache(org.id)
        unlocked = True

    _, plan_def = get_org_entitlements(db, org.id)
    if unlocked:
        msg = f"{plan_def.label} plan confirmed active with Razorpay."
    elif remote_status in {"created", "authenticated"}:
        msg = "Razorpay is still finalizing the initial charge. Please check again in a moment."
    else:
        msg = f"Latest Razorpay subscription status: {remote_status or org.subscription_status}."

    return SyncSubscriptionResponse(
        status=org.subscription_status,
        effective_plan=plan_def.tier.value,
        plan_label=plan_def.label,
        unlocked=unlocked,
        message=msg,
    )


def _to_support_query_item(q: BillingSupportQuery) -> BillingSupportQueryItem:
    return BillingSupportQueryItem(
        id=str(q.id),
        category=q.category,
        subject=q.subject,
        message=q.message,
        user_email=q.user_email,
        razorpay_payment_id=q.razorpay_payment_id,
        razorpay_subscription_id=q.razorpay_subscription_id,
        plan_at_submission=q.plan_at_submission,
        subscription_status_at_submission=q.subscription_status_at_submission,
        status=q.status,
        email_delivery_status=q.email_delivery_status,
        support_email=q.support_email,
        created_at=q.created_at,
        updated_at=q.updated_at,
    )


@router.get("/support-queries", response_model=list[BillingSupportQueryItem])
def list_billing_support_queries(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[BillingSupportQueryItem]:
    rows = db.scalars(
        select(BillingSupportQuery)
        .where(BillingSupportQuery.org_id == current_user.org_id)
        .order_by(BillingSupportQuery.created_at.desc())
        .limit(25)
    ).all()
    return [_to_support_query_item(r) for r in rows]


@router.post("/support-queries", response_model=BillingSupportQueryItem, status_code=201)
def create_billing_support_query(
    payload: CreateBillingSupportQueryRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BillingSupportQueryItem:
    settings = get_settings()
    org, plan_def = get_org_entitlements(db, current_user.org_id)
    support_email = settings.BILLING_SUPPORT_EMAIL.strip() or "support@saveyourcred.com"
    sub_id = org.pending_razorpay_subscription_id or org.razorpay_subscription_id
    payment_id = (payload.razorpay_payment_id or "").strip() or None

    query = BillingSupportQuery(
        id=uuid.uuid4(),
        org_id=org.id,
        user_id=current_user.id,
        user_email=current_user.email,
        user_name=current_user.full_name,
        category=payload.category,
        subject=payload.subject.strip(),
        message=payload.message.strip(),
        razorpay_payment_id=payment_id,
        razorpay_subscription_id=sub_id,
        plan_at_submission=plan_def.tier.value,
        subscription_status_at_submission=org.subscription_status,
        status="open",
        email_delivery_status="queued",
        support_email=support_email,
    )
    db.add(query)
    db.flush()

    subj, text_body, html_body = render_billing_support_email(
        ticket_id=str(query.id),
        user_name=current_user.full_name,
        user_email=current_user.email,
        org_name=org.name,
        org_id=str(org.id),
        category=query.category,
        issue_subject=query.subject,
        issue_message=query.message,
        plan_label=plan_def.label,
        subscription_status=org.subscription_status,
        razorpay_subscription_id=sub_id,
        razorpay_payment_id=payment_id,
    )
    query.email_delivery_status = send_billing_support_email(
        to_email=support_email,
        subject=subj,
        text_body=text_body,
        html_body=html_body,
        reply_to=current_user.email,
    )

    record_audit_event(
        db,
        org_id=org.id,
        actor_user_id=current_user.id,
        action="billing.support_query_created",
        target_type="billing_support_query",
        target_id=str(query.id),
        details={
            "category": query.category,
            "support_email": support_email,
            "email_delivery_status": query.email_delivery_status,
        },
    )
    db.commit()
    db.refresh(query)
    return _to_support_query_item(query)


@router.post("/cancel", response_model=CancelSubscriptionResponse)
def cancel_active_subscription(
    current_user: User = Depends(require_roles(UserRole.OWNER)),
    db: Session = Depends(get_db),
    rzp: RazorpayClient = Depends(get_razorpay_client),
) -> CancelSubscriptionResponse:
    org = db.scalar(
        select(Organization).where(Organization.id == current_user.org_id).with_for_update()
    )
    if not org or not org.razorpay_subscription_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active Razorpay subscription to cancel.",
        )
    if org.subscription_status not in {"active", "authenticated", "pending"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Subscription cannot be cancelled in status '{org.subscription_status}'.",
        )

    rzp.cancel_subscription(
        subscription_id=org.razorpay_subscription_id,
        cancel_at_cycle_end=True,
    )
    org.subscription_status = "cancelled"
    record_audit_event(
        db,
        org_id=org.id,
        actor_user_id=current_user.id,
        action="billing.subscription_cancelled",
        target_type="organization",
        target_id=str(org.id),
        details={
            "subscription_id": org.razorpay_subscription_id,
            "current_period_end": (
                org.current_period_end.isoformat() if org.current_period_end else None
            ),
        },
    )
    db.commit()
    invalidate_org_cache(org.id)
    return CancelSubscriptionResponse(
        status=org.subscription_status,
        current_period_end=org.current_period_end,
        message="Subscription cancelled. Paid features remain active until the end of your current billing period.",
    )


@router.post("/webhook")
async def razorpay_webhook(
    request: Request,
    db: Session = Depends(get_db),
    rzp: RazorpayClient = Depends(get_razorpay_client),
) -> dict[str, str]:
    """Handle signed Razorpay subscription lifecycle webhooks (exempt from login & CSRF)."""
    settings = get_settings()
    webhook_secret = (settings.RAZORPAY_WEBHOOK_SECRET or "").strip()
    if not webhook_secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Webhook secret not configured",
        )

    raw_body = await request.body()
    sig = request.headers.get("X-Razorpay-Signature")
    if not verify_webhook_signature(raw_body=raw_body, signature=sig, webhook_secret=webhook_secret):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid webhook signature",
        )

    try:
        body = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Malformed webhook JSON"
        ) from exc

    event_type = str(body.get("event") or "")
    payload_obj = body.get("payload") or {}
    sub_entity = ((payload_obj.get("subscription") or {}).get("entity")) or {}
    pay_entity = ((payload_obj.get("payment") or {}).get("entity")) or {}
    sub_id = str(sub_entity.get("id") or pay_entity.get("subscription_id") or "")
    event_created_at = _ts_to_dt(body.get("created_at"))
    header_event_id = (request.headers.get("X-Razorpay-Event-Id") or "").strip()
    event_id = (
        header_event_id
        or f"{event_type}:{sub_id}:{pay_entity.get('id', '')}:{body.get('created_at', '')}"
    )

    if db.scalar(select(BillingWebhookEvent).where(BillingWebhookEvent.event_id == event_id)):
        return {"status": "ignored", "reason": "duplicate"}

    org: Organization | None = None
    if sub_id:
        org = db.scalar(
            select(Organization)
            .where(
                or_(
                    Organization.razorpay_subscription_id == sub_id,
                    Organization.pending_razorpay_subscription_id == sub_id,
                )
            )
            .with_for_update()
        )
    if org is None:
        notes_org = (sub_entity.get("notes") or {}).get("org_id")
        if notes_org:
            try:
                org = db.scalar(
                    select(Organization)
                    .where(Organization.id == uuid.UUID(str(notes_org)))
                    .with_for_update()
                )
            except ValueError:
                org = None

    if org is None:
        db.add(
            BillingWebhookEvent(
                event_id=event_id,
                event_type=event_type,
                razorpay_subscription_id=sub_id or None,
                event_created_at=event_created_at,
            )
        )
        db.commit()
        return {"status": "ignored", "reason": "unknown_organization"}

    if (
        event_created_at is not None
        and org.last_webhook_event_at is not None
        and _ensure_utc(event_created_at) < _ensure_utc(org.last_webhook_event_at)
    ):
        db.add(
            BillingWebhookEvent(
                event_id=event_id,
                event_type=event_type,
                razorpay_subscription_id=sub_id or None,
                org_id=org.id,
                event_created_at=event_created_at,
            )
        )
        db.commit()
        return {"status": "ignored", "reason": "out_of_order"}

    if event_type in {"subscription.charged", "subscription.activated"}:
        rzp_plan_id = str(sub_entity.get("plan_id") or "")
        period_end = _ts_to_dt(sub_entity.get("current_end") or sub_entity.get("charge_at"))
        _activate_subscription_for_org(
            org=org,
            sub_id=sub_id,
            rzp_plan_id=rzp_plan_id,
            period_end=period_end,
            rzp=rzp,
            settings=settings,
        )

    elif event_type in {"subscription.pending", "payment.failed"}:
        if sub_id and sub_id == org.razorpay_subscription_id:
            if org.plan != PlanTier.STARTER.value and org.subscription_status in {
                "active",
                "pending",
            }:
                org.subscription_status = "pending"
                if org.grace_period_ends_at is None:
                    base_dt = event_created_at or datetime.now(UTC)
                    org.grace_period_ends_at = _ensure_utc(base_dt) + timedelta(
                        days=SUBSCRIPTION_GRACE_DAYS
                    )
    elif event_type == "subscription.halted":
        if sub_id == org.razorpay_subscription_id:
            org.subscription_status = "halted"
            org.grace_period_ends_at = None
    elif event_type == "subscription.cancelled":
        if sub_id == org.razorpay_subscription_id:
            org.subscription_status = "cancelled"
            period_end = _ts_to_dt(sub_entity.get("current_end") or sub_entity.get("ended_at"))
            if period_end is not None:
                org.current_period_end = period_end
    elif event_type in {"subscription.completed", "subscription.expired"}:
        if sub_id == org.razorpay_subscription_id:
            org.subscription_status = event_type.split(".")[-1]
            org.grace_period_ends_at = None
            period_end = _ts_to_dt(sub_entity.get("current_end") or sub_entity.get("ended_at"))
            if period_end is not None:
                org.current_period_end = period_end

    if event_created_at is not None:
        org.last_webhook_event_at = event_created_at

    db.add(
        BillingWebhookEvent(
            event_id=event_id,
            event_type=event_type,
            razorpay_subscription_id=sub_id or None,
            org_id=org.id,
            event_created_at=event_created_at,
        )
    )
    record_audit_event(
        db,
        org_id=org.id,
        actor_user_id=None,
        action=f"billing.webhook.{event_type or 'unknown'}",
        target_type="organization",
        target_id=str(org.id),
        details={
            "event_id": event_id,
            "subscription_id": sub_id,
            "plan": org.plan,
            "subscription_status": org.subscription_status,
        },
    )
    db.commit()
    invalidate_org_cache(org.id)
    return {"status": "processed"}
