"""Add scan_schedules table

Revision ID: 0003_scan_schedules
Revises: 0002_scans_and_findings
Create Date: 2026-12-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003_scan_schedules"
down_revision: str | None = "0002_scans_and_findings"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "scan_schedules",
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
            unique=True,
        ),
        sa.Column(
            "cadence",
            sa.Enum("daily", "weekly", name="schedule_cadence"),
            nullable=False,
        ),
        sa.Column("hour_utc", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("day_of_week", sa.String(length=16), nullable=True),
        sa.Column("cron_expression", sa.String(length=128), nullable=False),
        sa.Column(
            "regions",
            sa.JSON().with_variant(postgresql.JSONB(), "postgresql"),
            nullable=True,
        ),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("eventbridge_schedule_name", sa.String(length=128), nullable=False),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_scan_schedules_org_id", "scan_schedules", ["org_id"])
    op.create_index("ix_scan_schedules_aws_account_id", "scan_schedules", ["aws_account_id"])
    op.create_index("ix_scan_schedules_enabled", "scan_schedules", ["enabled"])
    op.create_index("ix_scan_schedules_next_run_at", "scan_schedules", ["next_run_at"])


def downgrade() -> None:
    op.drop_table("scan_schedules")
    op.execute("DROP TYPE IF EXISTS schedule_cadence")
