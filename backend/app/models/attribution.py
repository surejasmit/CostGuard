import uuid
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, utcnow

DEFAULT_ATTRIBUTION_TAG_KEYS: list[str] = ["Owner", "CreatedBy", "Team", "aws:createdBy"]


class OwnerType(StrEnum):
    IAM_USER = "iam_user"
    ASSUMED_ROLE = "assumed_role"
    ROOT = "root"
    SERVICE = "service"
    UNKNOWN = "unknown"


class AttributionMethod(StrEnum):
    TAG = "tag"
    CLOUDTRAIL = "cloudtrail"
    NONE = "none"


class AttributionConfidence(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    NONE = "none"


class AttributionSettings(Base, TimestampMixin):
    __tablename__ = "attribution_settings"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("aws_accounts.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    tag_keys: Mapped[list[str]] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"),
        default=lambda: list(DEFAULT_ATTRIBUTION_TAG_KEYS),
        nullable=False,
    )
    cloudtrail_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    athena_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    cost_explorer_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    retention_days: Mapped[int] = mapped_column(Integer, default=90, nullable=False)


class OwnerMapping(Base, TimestampMixin):
    __tablename__ = "owner_mapping"
    __table_args__ = (
        UniqueConstraint("account_id", "raw_identity", name="uq_owner_mapping_account_identity"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("aws_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    raw_identity: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    team: Mapped[str | None] = mapped_column(String(128), nullable=True)


class ResourceAttribution(Base, TimestampMixin):
    __tablename__ = "resource_attribution"
    __table_args__ = (
        UniqueConstraint(
            "account_id",
            "resource_type",
            "region",
            "resource_id",
            name="uq_resource_attribution_identity",
        ),
        Index("ix_resource_attribution_account_owner", "account_id", "owner"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("aws_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    resource_id: Mapped[str] = mapped_column(String(255), nullable=False)
    resource_arn: Mapped[str | None] = mapped_column(String(512), nullable=True)
    resource_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    region: Mapped[str] = mapped_column(String(32), nullable=False, index=True)

    owner: Mapped[str] = mapped_column(String(255), nullable=False, default="Unattributed")
    owner_type: Mapped[OwnerType] = mapped_column(
        Enum(OwnerType, name="owner_type", values_callable=lambda x: [e.value for e in x]),
        default=OwnerType.UNKNOWN,
        nullable=False,
    )
    method: Mapped[AttributionMethod] = mapped_column(
        Enum(
            AttributionMethod,
            name="attribution_method",
            values_callable=lambda x: [e.value for e in x],
        ),
        default=AttributionMethod.NONE,
        nullable=False,
    )
    confidence: Mapped[AttributionConfidence] = mapped_column(
        Enum(
            AttributionConfidence,
            name="attribution_confidence",
            values_callable=lambda x: [e.value for e in x],
        ),
        default=AttributionConfidence.NONE,
        nullable=False,
    )
    evidence_json: Mapped[dict[str, Any]] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"),
        default=dict,
        nullable=False,
    )
    estimated_monthly_cost_usd: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        default=Decimal("0.00"),
        nullable=False,
    )
    waste_monthly_cost_usd: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        default=Decimal("0.00"),
        nullable=False,
    )
    first_seen: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        nullable=False,
    )
    last_verified: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        nullable=False,
    )


class OwnerCostDaily(Base, TimestampMixin):
    __tablename__ = "owner_cost_daily"
    __table_args__ = (
        UniqueConstraint(
            "account_id",
            "owner",
            "date",
            name="uq_owner_cost_daily_account_owner_date",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("aws_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    owner: Mapped[str] = mapped_column(String(255), nullable=False)
    date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    estimated_cost: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        default=Decimal("0.00"),
        nullable=False,
    )
    waste_cost: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        default=Decimal("0.00"),
        nullable=False,
    )
    billed_cost: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
