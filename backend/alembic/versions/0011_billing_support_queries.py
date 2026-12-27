"""Add billing support queries table for customer payment issue tracking

Revision ID: 0011_billing_support_queries
Revises: 0010_razorpay_subscriptions
Create Date: 2026-12-27
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0011_billing_support_queries"
down_revision: str | None = "0010_razorpay_subscriptions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    if sa.inspect(bind).has_table("billing_support_queries"):
        return

    op.create_table(
        "billing_support_queries",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "org_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("user_email", sa.String(length=320), nullable=False),
        sa.Column("user_name", sa.String(length=255), nullable=False),
        sa.Column(
            "category",
            sa.String(length=48),
            nullable=False,
            server_default="payment_issue",
        ),
        sa.Column("subject", sa.String(length=160), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("razorpay_payment_id", sa.String(length=64), nullable=True),
        sa.Column("razorpay_subscription_id", sa.String(length=64), nullable=True),
        sa.Column("plan_at_submission", sa.String(length=32), nullable=False),
        sa.Column("subscription_status_at_submission", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="open"),
        sa.Column(
            "email_delivery_status",
            sa.String(length=32),
            nullable=False,
            server_default="queued",
        ),
        sa.Column("support_email", sa.String(length=320), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        op.f("ix_billing_support_queries_org_id"),
        "billing_support_queries",
        ["org_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_billing_support_queries_user_id"),
        "billing_support_queries",
        ["user_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_billing_support_queries_user_id"), table_name="billing_support_queries")
    op.drop_index(op.f("ix_billing_support_queries_org_id"), table_name="billing_support_queries")
    op.drop_table("billing_support_queries")
