"""Add scan_jobs and findings tables

Revision ID: 0002_scans_and_findings
Revises: 0001_initial_schema
Create Date: 2026-12-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_scans_and_findings"
down_revision: str | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "scan_jobs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "org_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "aws_account_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("aws_accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "triggered_by_user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "trigger",
            sa.Enum("manual", "scheduled", name="scan_trigger"),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum("pending", "running", "completed", "partial", "failed", name="scan_status"),
            nullable=False,
        ),
        sa.Column(
            "regions_scanned",
            sa.JSON().with_variant(postgresql.JSONB(), "postgresql"),
            nullable=False,
        ),
        sa.Column("findings_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "total_monthly_savings_usd",
            sa.Numeric(12, 2),
            nullable=False,
            server_default="0.00",
        ),
        sa.Column(
            "region_errors",
            sa.JSON().with_variant(postgresql.JSONB(), "postgresql"),
            nullable=False,
        ),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_scan_jobs_org_id", "scan_jobs", ["org_id"])
    op.create_index("ix_scan_jobs_aws_account_id", "scan_jobs", ["aws_account_id"])
    op.create_index("ix_scan_jobs_status", "scan_jobs", ["status"])

    op.create_table(
        "findings",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "org_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "aws_account_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("aws_accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "last_scan_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("scan_jobs.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("resource_id", sa.String(length=256), nullable=False),
        sa.Column("resource_arn", sa.String(length=512), nullable=True),
        sa.Column("region", sa.String(length=64), nullable=False),
        sa.Column("resource_type", sa.String(length=64), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column(
            "evidence",
            sa.JSON().with_variant(postgresql.JSONB(), "postgresql"),
            nullable=False,
        ),
        sa.Column(
            "tags",
            sa.JSON().with_variant(postgresql.JSONB(), "postgresql"),
            nullable=False,
        ),
        sa.Column(
            "estimated_monthly_savings_usd",
            sa.Numeric(12, 2),
            nullable=False,
            server_default="0.00",
        ),
        sa.Column(
            "risk_level",
            sa.Enum("low", "medium", "high", name="risk_level"),
            nullable=False,
        ),
        sa.Column("recommended_action", sa.String(length=128), nullable=False),
        sa.Column(
            "status",
            sa.Enum("open", "ignored", "approved", "remediated", "resolved", name="finding_status"),
            nullable=False,
        ),
        sa.Column("consecutive_scans", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "aws_account_id",
            "resource_type",
            "region",
            "resource_id",
            name="uq_finding_resource_identity",
        ),
    )
    op.create_index("ix_findings_org_id", "findings", ["org_id"])
    op.create_index("ix_findings_aws_account_id", "findings", ["aws_account_id"])
    op.create_index("ix_findings_last_scan_id", "findings", ["last_scan_id"])
    op.create_index("ix_findings_resource_id", "findings", ["resource_id"])
    op.create_index("ix_findings_region", "findings", ["region"])
    op.create_index("ix_findings_resource_type", "findings", ["resource_type"])
    op.create_index(
        "ix_findings_estimated_monthly_savings_usd",
        "findings",
        ["estimated_monthly_savings_usd"],
    )
    op.create_index("ix_findings_risk_level", "findings", ["risk_level"])
    op.create_index("ix_findings_status", "findings", ["status"])
    op.create_index("ix_findings_last_seen_at", "findings", ["last_seen_at"])


def downgrade() -> None:
    op.drop_table("findings")
    op.drop_table("scan_jobs")
    op.execute("DROP TYPE IF EXISTS finding_status")
    op.execute("DROP TYPE IF EXISTS risk_level")
    op.execute("DROP TYPE IF EXISTS scan_status")
    op.execute("DROP TYPE IF EXISTS scan_trigger")
