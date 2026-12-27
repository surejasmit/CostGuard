"""Add grace_period_ends_at column to organizations for failed renewal grace window

Revision ID: 0012_subscription_grace_period
Revises: 0011_billing_support_queries
Create Date: 2026-12-27
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0012_subscription_grace_period"
down_revision: str | None = "0011_billing_support_queries"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    cols = {c["name"] for c in sa.inspect(bind).get_columns("organizations")}
    if "grace_period_ends_at" not in cols:
        op.add_column(
            "organizations",
            sa.Column("grace_period_ends_at", sa.DateTime(timezone=True), nullable=True),
        )


def downgrade() -> None:
    op.drop_column("organizations", "grace_period_ends_at")
