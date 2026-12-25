"""Add Razorpay subscription columns to organizations and billing webhook events table

Revision ID: 0010_razorpay_subscriptions
Revises: 0009_auth_security_sample
Create Date: 2026-12-25
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0010_razorpay_subscriptions"
down_revision: str | None = "0009_auth_security_sample"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "organizations",
        sa.Column("plan", sa.String(length=32), nullable=False, server_default="starter"),
    )
    op.add_column(
        "organizations",
        sa.Column(
            "subscription_status",
            sa.String(length=32),
            nullable=False,
            server_default="free",
        ),
    )
    op.add_column(
        "organizations",
        sa.Column("razorpay_subscription_id", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "organizations",
        sa.Column("pending_razorpay_subscription_id", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "organizations",
        sa.Column("razorpay_plan_id", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "organizations",
        sa.Column("billing_cycle", sa.String(length=16), nullable=True),
    )
    op.add_column(
        "organizations",
        sa.Column("current_period_end", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "organizations",
        sa.Column("last_webhook_event_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        op.f("ix_organizations_razorpay_subscription_id"),
        "organizations",
        ["razorpay_subscription_id"],
        unique=True,
    )
    op.create_index(
        op.f("ix_organizations_pending_razorpay_subscription_id"),
        "organizations",
        ["pending_razorpay_subscription_id"],
        unique=False,
    )

    op.create_table(
        "billing_webhook_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("event_id", sa.String(length=128), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("razorpay_subscription_id", sa.String(length=64), nullable=True),
        sa.Column(
            "org_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("event_created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        op.f("ix_billing_webhook_events_event_id"),
        "billing_webhook_events",
        ["event_id"],
        unique=True,
    )
    op.create_index(
        op.f("ix_billing_webhook_events_razorpay_subscription_id"),
        "billing_webhook_events",
        ["razorpay_subscription_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_billing_webhook_events_org_id"),
        "billing_webhook_events",
        ["org_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_billing_webhook_events_org_id"), table_name="billing_webhook_events")
    op.drop_index(
        op.f("ix_billing_webhook_events_razorpay_subscription_id"),
        table_name="billing_webhook_events",
    )
    op.drop_index(op.f("ix_billing_webhook_events_event_id"), table_name="billing_webhook_events")
    op.drop_table("billing_webhook_events")

    op.drop_index(
        op.f("ix_organizations_pending_razorpay_subscription_id"),
        table_name="organizations",
    )
    op.drop_index(op.f("ix_organizations_razorpay_subscription_id"), table_name="organizations")
    op.drop_column("organizations", "last_webhook_event_at")
    op.drop_column("organizations", "current_period_end")
    op.drop_column("organizations", "billing_cycle")
    op.drop_column("organizations", "razorpay_plan_id")
    op.drop_column("organizations", "pending_razorpay_subscription_id")
    op.drop_column("organizations", "razorpay_subscription_id")
    op.drop_column("organizations", "subscription_status")
    op.drop_column("organizations", "plan")
