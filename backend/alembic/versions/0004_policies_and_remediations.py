"""Add remediation_policies and remediation_jobs tables

Revision ID: 0004_policies_and_remediations
Revises: 0003_scan_schedules
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004_policies_and_remediations"
down_revision: str | None = "0003_scan_schedules"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "remediation_policies",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "org_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("action_type", sa.String(length=64), nullable=False),
        sa.Column(
            "mode",
            sa.Enum("off", "notify", "approval", "auto", name="policy_mode"),
            nullable=False,
        ),
        sa.Column("grace_period_days", sa.Integer(), nullable=False, server_default="7"),
        sa.Column("min_consecutive_scans", sa.Integer(), nullable=False, server_default="2"),
        sa.Column(
            "allow_medium_high_auto",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("max_actions_per_run", sa.Integer(), nullable=False, server_default="10"),
        sa.Column(
            "max_savings_per_run_usd",
            sa.Numeric(12, 2),
            nullable=False,
            server_default="500.00",
        ),
        sa.Column(
            "excluded_tags",
            sa.JSON().with_variant(postgresql.JSONB(), "postgresql"),
            nullable=False,
        ),
        sa.Column(
            "excluded_resource_ids",
            sa.JSON().with_variant(postgresql.JSONB(), "postgresql"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("org_id", "action_type", name="uq_org_action_policy"),
    )
    op.create_index("ix_remediation_policies_org_id", "remediation_policies", ["org_id"])
    op.create_index("ix_remediation_policies_action_type", "remediation_policies", ["action_type"])

    op.create_table(
        "remediation_jobs",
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
            "finding_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("findings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("action_type", sa.String(length=64), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False, unique=True),
        sa.Column(
            "status",
            sa.Enum(
                "pending_approval",
                "approved",
                "queued",
                "running",
                "succeeded",
                "failed",
                "rejected",
                "rolled_back",
                name="remediation_status",
            ),
            nullable=False,
        ),
        sa.Column("dry_run", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column(
            "requested_by_user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "approved_by_user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_reason", sa.Text(), nullable=True),
        sa.Column(
            "backup_ref",
            sa.JSON().with_variant(postgresql.JSONB(), "postgresql"),
            nullable=False,
        ),
        sa.Column(
            "result_details",
            sa.JSON().with_variant(postgresql.JSONB(), "postgresql"),
            nullable=False,
        ),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rolled_back_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "rolled_back_by_user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_remediation_jobs_org_id", "remediation_jobs", ["org_id"])
    op.create_index("ix_remediation_jobs_aws_account_id", "remediation_jobs", ["aws_account_id"])
    op.create_index("ix_remediation_jobs_finding_id", "remediation_jobs", ["finding_id"])
    op.create_index("ix_remediation_jobs_action_type", "remediation_jobs", ["action_type"])
    op.create_index("ix_remediation_jobs_status", "remediation_jobs", ["status"])


def downgrade() -> None:
    op.drop_table("remediation_jobs")
    op.drop_table("remediation_policies")
    op.execute("DROP TYPE IF EXISTS remediation_status")
    op.execute("DROP TYPE IF EXISTS policy_mode")
