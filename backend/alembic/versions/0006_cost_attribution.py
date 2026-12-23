"""Add cost attribution tables (settings, mappings, resource attribution, daily cost)

Revision ID: 0006_cost_attribution
Revises: 0005_notification_channels
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0006_cost_attribution"
down_revision: str | None = "0005_notification_channels"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "attribution_settings",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "org_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "account_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("aws_accounts.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column(
            "tag_keys",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("cloudtrail_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("athena_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("cost_explorer_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("retention_days", sa.Integer(), nullable=False, server_default="90"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_attribution_settings_org_id", "attribution_settings", ["org_id"])

    op.create_table(
        "owner_mapping",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "org_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "account_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("aws_accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("raw_identity", sa.String(length=255), nullable=False),
        sa.Column("display_name", sa.String(length=255), nullable=False),
        sa.Column("team", sa.String(length=128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("account_id", "raw_identity", name="uq_owner_mapping_account_identity"),
    )
    op.create_index("ix_owner_mapping_org_id", "owner_mapping", ["org_id"])
    op.create_index("ix_owner_mapping_account_id", "owner_mapping", ["account_id"])

    op.create_table(
        "resource_attribution",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "org_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "account_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("aws_accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("resource_id", sa.String(length=255), nullable=False),
        sa.Column("resource_arn", sa.String(length=512), nullable=True),
        sa.Column("resource_type", sa.String(length=64), nullable=False),
        sa.Column("region", sa.String(length=32), nullable=False),
        sa.Column("owner", sa.String(length=255), nullable=False),
        sa.Column(
            "owner_type",
            sa.Enum(
                "iam_user",
                "assumed_role",
                "root",
                "service",
                "unknown",
                name="owner_type",
            ),
            nullable=False,
        ),
        sa.Column(
            "method",
            sa.Enum("tag", "cloudtrail", "none", name="attribution_method"),
            nullable=False,
        ),
        sa.Column(
            "confidence",
            sa.Enum("high", "medium", "none", name="attribution_confidence"),
            nullable=False,
        ),
        sa.Column(
            "evidence_json",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column(
            "estimated_monthly_cost_usd",
            sa.Numeric(precision=12, scale=2),
            nullable=False,
            server_default="0.00",
        ),
        sa.Column(
            "waste_monthly_cost_usd",
            sa.Numeric(precision=12, scale=2),
            nullable=False,
            server_default="0.00",
        ),
        sa.Column("first_seen", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_verified", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "account_id",
            "resource_type",
            "region",
            "resource_id",
            name="uq_resource_attribution_identity",
        ),
    )
    op.create_index("ix_resource_attribution_org_id", "resource_attribution", ["org_id"])
    op.create_index("ix_resource_attribution_account_id", "resource_attribution", ["account_id"])
    op.create_index(
        "ix_resource_attribution_resource_type", "resource_attribution", ["resource_type"]
    )
    op.create_index("ix_resource_attribution_region", "resource_attribution", ["region"])
    op.create_index(
        "ix_resource_attribution_account_owner",
        "resource_attribution",
        ["account_id", "owner"],
    )

    op.create_table(
        "owner_cost_daily",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "org_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "account_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("aws_accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("owner", sa.String(length=255), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column(
            "estimated_cost",
            sa.Numeric(precision=12, scale=2),
            nullable=False,
            server_default="0.00",
        ),
        sa.Column(
            "waste_cost",
            sa.Numeric(precision=12, scale=2),
            nullable=False,
            server_default="0.00",
        ),
        sa.Column("billed_cost", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "account_id",
            "owner",
            "date",
            name="uq_owner_cost_daily_account_owner_date",
        ),
    )
    op.create_index("ix_owner_cost_daily_org_id", "owner_cost_daily", ["org_id"])
    op.create_index("ix_owner_cost_daily_account_id", "owner_cost_daily", ["account_id"])
    op.create_index("ix_owner_cost_daily_date", "owner_cost_daily", ["date"])


def downgrade() -> None:
    op.drop_table("owner_cost_daily")
    op.drop_table("resource_attribution")
    op.drop_table("owner_mapping")
    op.drop_table("attribution_settings")
    sa.Enum(name="attribution_confidence").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="attribution_method").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="owner_type").drop(op.get_bind(), checkfirst=True)
