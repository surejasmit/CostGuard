from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class CreateSubscriptionRequest(BaseModel):
    plan: Literal["growth", "team"]
    billing_cycle: Literal["monthly", "annual"] = "monthly"
    currency: Literal["INR", "USD"] = "INR"


class CreateSubscriptionResponse(BaseModel):
    subscription_id: str
    key_id: str
    plan: str
    billing_cycle: str
    currency: str
    amount_minor: int
    org_name: str
    customer_email: str
    customer_name: str
    description: str


class VerifyPaymentRequest(BaseModel):
    razorpay_payment_id: str = Field(min_length=4, max_length=128)
    razorpay_subscription_id: str = Field(min_length=4, max_length=128)
    razorpay_signature: str = Field(min_length=16, max_length=256)


class VerifyPaymentResponse(BaseModel):
    status: Literal["processing"]
    message: str


class CancelSubscriptionResponse(BaseModel):
    status: str
    current_period_end: datetime | None = None
    message: str


class BillingPlanCatalogItem(BaseModel):
    plan: str
    label: str
    max_aws_accounts: int | None
    bullets: list[str] = Field(default_factory=list)
    monthly_inr: int
    annual_inr_per_month: int
    annual_inr_total: int
    monthly_usd: int
    annual_usd_per_month: int
    annual_usd_total: int
    inr_configured: bool
    usd_configured: bool


class BillingStatusResponse(BaseModel):
    org_id: str
    effective_plan: str
    stored_plan: str
    plan_label: str
    subscription_status: str
    billing_cycle: str | None = None
    razorpay_subscription_id: str | None = None
    current_period_end: datetime | None = None
    grace_period_ends_at: datetime | None = None
    accounts_used: int
    account_limit: int | None = None
    features: dict[str, bool]
    razorpay_configured: bool
    test_mode_only: bool
    is_owner: bool
    support_email: str
    plans: list[BillingPlanCatalogItem]


class SyncSubscriptionResponse(BaseModel):
    status: str
    effective_plan: str
    plan_label: str
    unlocked: bool
    message: str


class CreateBillingSupportQueryRequest(BaseModel):
    category: Literal[
        "payment_failed",
        "plan_not_unlocked",
        "double_charge",
        "invoice_refund",
        "other",
    ] = "payment_failed"
    subject: str = Field(min_length=3, max_length=160)
    message: str = Field(min_length=10, max_length=4000)
    razorpay_payment_id: str | None = Field(default=None, max_length=64)


class BillingSupportQueryItem(BaseModel):
    id: str
    category: str
    subject: str
    message: str
    user_email: str
    razorpay_payment_id: str | None = None
    razorpay_subscription_id: str | None = None
    plan_at_submission: str
    subscription_status_at_submission: str
    status: str
    email_delivery_status: str
    support_email: str
    created_at: datetime
    updated_at: datetime
