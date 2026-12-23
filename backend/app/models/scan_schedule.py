import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import JSON, Boolean, DateTime, Enum, ForeignKey, Integer, String, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class ScheduleCadence(StrEnum):
    DAILY = "daily"
    WEEKLY = "weekly"


class ScanSchedule(Base, TimestampMixin):
    __tablename__ = "scan_schedules"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    aws_account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("aws_accounts.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    cadence: Mapped[ScheduleCadence] = mapped_column(
        Enum(
            ScheduleCadence, name="schedule_cadence", values_callable=lambda x: [e.value for e in x]
        ),
        nullable=False,
        default=ScheduleCadence.DAILY,
    )
    hour_utc: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    day_of_week: Mapped[str | None] = mapped_column(String(16), nullable=True)  # e.g. MON..SUN
    cron_expression: Mapped[str] = mapped_column(String(128), nullable=False)
    regions: Mapped[list[str] | None] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=True,
    )
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    eventbridge_schedule_name: Mapped[str] = mapped_column(String(128), nullable=False)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_run_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
