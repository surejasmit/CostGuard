"""Add owner scoping and pre-action owner notification columns to remediation policies

Revision ID: 0008_owner_policy_scope
Revises: 0007_performance_indexes
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0008_owner_policy_scope"
down_revision: str | None = "0007_performance_indexes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "remediation_policies",
        sa.Column(
            "scoped_owners",
            sa.JSON().with_variant(postgresql.JSONB(), "postgresql"),
            nullable=False,
            server_default="[]",
        ),
    )
    op.add_column(
        "remediation_policies",
        sa.Column(
            "notify_owner_before_auto",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
    )


def downgrade() -> None:
    op.drop_column("remediation_policies", "notify_owner_before_auto")
    op.drop_column("remediation_policies", "scoped_owners")
