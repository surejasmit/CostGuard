import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import DateTime, Integer, String, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class PlanTier(StrEnum):
    STARTER = "starter"
    GROWTH = "growth"
    TEAM = "team"


class Organization(Base, TimestampMixin):
    __tablename__ = "organizations"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(255), nullable=False)

    plan: Mapped[str] = mapped_column(
        String(32), nullable=False, default=PlanTier.STARTER.value, server_default="starter"
    )
    subscription_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="free", server_default="free"
    )
    razorpay_subscription_id: Mapped[str | None] = mapped_column(
        String(64), nullable=True, unique=True, index=True
    )
    pending_razorpay_subscription_id: Mapped[str | None] = mapped_column(
        String(64), nullable=True, index=True
    )
    razorpay_plan_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    billing_cycle: Mapped[str | None] = mapped_column(String(16), nullable=True)
    current_period_end: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    grace_period_ends_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_webhook_event_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    account_credits_used: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )

    users = relationship("User", back_populates="organization", cascade="all, delete-orphan")
    aws_accounts = relationship(
        "AWSAccount", back_populates="organization", cascade="all, delete-orphan"
    )
