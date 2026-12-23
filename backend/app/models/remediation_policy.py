import uuid
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    JSON,
    Boolean,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class PolicyMode(StrEnum):
    OFF = "off"
    NOTIFY = "notify"
    APPROVAL = "approval"
    AUTO = "auto"


class RemediationPolicy(Base, TimestampMixin):
    __tablename__ = "remediation_policies"
    __table_args__ = (UniqueConstraint("org_id", "action_type", name="uq_org_action_policy"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    action_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    mode: Mapped[PolicyMode] = mapped_column(
        Enum(PolicyMode, name="policy_mode", values_callable=lambda x: [e.value for e in x]),
        nullable=False,
        default=PolicyMode.NOTIFY,
    )
    grace_period_days: Mapped[int] = mapped_column(Integer, default=7, nullable=False)
    min_consecutive_scans: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    allow_medium_high_auto: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    max_actions_per_run: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    max_savings_per_run_usd: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("500.00"), nullable=False
    )
    excluded_tags: Mapped[dict[str, str]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        default=lambda: {"costguard:ignore": "true"},
        nullable=False,
    )
    excluded_resource_ids: Mapped[list[str]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        default=list,
        nullable=False,
    )
    scoped_owners: Mapped[list[str]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        default=list,
        nullable=False,
    )
    notify_owner_before_auto: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
    )
