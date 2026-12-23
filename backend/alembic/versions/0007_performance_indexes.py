"""Add composite performance indexes for findings, scans, audit logs, accounts, remediations

Revision ID: 0007_performance_indexes
Revises: 0006_cost_attribution
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0007_performance_indexes"
down_revision: str | None = "0006_cost_attribution"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "ix_findings_org_status_savings",
        "findings",
        ["org_id", "status", sa.text("estimated_monthly_savings_usd DESC")],
    )
    op.create_index(
        "ix_scan_jobs_org_created",
        "scan_jobs",
        ["org_id", sa.text("created_at DESC")],
    )
    op.create_index(
        "ix_audit_logs_org_created",
        "audit_logs",
        ["org_id", sa.text("created_at DESC")],
    )
    op.create_index(
        "ix_remediation_jobs_org_status_created",
        "remediation_jobs",
        ["org_id", "status", sa.text("created_at DESC")],
    )
    op.create_index(
        "ix_aws_accounts_org_status",
        "aws_accounts",
        ["org_id", "status"],
    )


def downgrade() -> None:
    op.drop_index("ix_aws_accounts_org_status", table_name="aws_accounts")
    op.drop_index("ix_remediation_jobs_org_status_created", table_name="remediation_jobs")
    op.drop_index("ix_audit_logs_org_created", table_name="audit_logs")
    op.drop_index("ix_scan_jobs_org_created", table_name="scan_jobs")
    op.drop_index("ix_findings_org_status_savings", table_name="findings")
