import uuid
from enum import StrEnum

from sqlalchemy import Boolean, Enum, ForeignKey, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class NotificationChannelType(StrEnum):
    SLACK = "slack"
    EMAIL = "email"


class NotificationChannel(Base, TimestampMixin):
    __tablename__ = "notification_channels"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    channel_type: Mapped[NotificationChannelType] = mapped_column(
        Enum(
            NotificationChannelType,
            name="notification_channel_type",
            values_callable=lambda x: [e.value for e in x],
        ),
        nullable=False,
    )
    # Slack webhook URLs are stored KMS-encrypted; email addresses are stored directly.
    target_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    target_preview: Mapped[str] = mapped_column(String(255), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)

    notify_on_scan_summary: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notify_on_approval_request: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notify_on_action_result: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notify_on_failure: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
