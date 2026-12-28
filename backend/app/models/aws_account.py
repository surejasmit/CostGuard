import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, String, Text, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class AccountStatus(StrEnum):
    PENDING = "pending"
    CONNECTED = "connected"
    ERROR = "error"


class AWSAccount(Base, TimestampMixin):
    __tablename__ = "aws_accounts"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    aws_account_id: Mapped[str | None] = mapped_column(String(12), nullable=True, index=True)

    role_arn_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    remediation_role_arn_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    external_id_encrypted: Mapped[str] = mapped_column(Text, nullable=False)

    status: Mapped[AccountStatus] = mapped_column(
        Enum(AccountStatus, name="account_status", values_callable=lambda x: [e.value for e in x]),
        nullable=False,
        default=AccountStatus.PENDING,
    )
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    credit_consumed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )

    organization = relationship("Organization", back_populates="aws_accounts")
