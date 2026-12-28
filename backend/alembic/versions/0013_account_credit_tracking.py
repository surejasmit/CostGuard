"""Track permanent AWS account connection credits on organizations

Revision ID: 0013_account_credit_tracking
Revises: 0012_subscription_grace_period
Create Date: 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0013_account_credit_tracking"
down_revision: str | None = "0012_subscription_grace_period"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    org_cols = {c["name"] for c in inspector.get_columns("organizations")}
    if "account_credits_used" not in org_cols:
        op.add_column(
            "organizations",
            sa.Column(
                "account_credits_used",
                sa.Integer(),
                nullable=False,
                server_default=sa.text("0"),
            ),
        )

    acct_cols = {c["name"] for c in inspector.get_columns("aws_accounts")}
    if "credit_consumed" not in acct_cols:
        op.add_column(
            "aws_accounts",
            sa.Column(
                "credit_consumed",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("false"),
            ),
        )

    # Backfill existing non-sample non-pending AWS accounts once.
    op.execute(
        sa.text(
            """
            UPDATE aws_accounts
            SET credit_consumed = true
            WHERE CAST(status AS VARCHAR) <> 'pending'
              AND NOT (
                COALESCE(aws_account_id, '') = '000000000999'
                AND name = 'Sample Sandbox AWS (Demo)'
              )
            """
        )
    )
    op.execute(
        sa.text(
            """
            UPDATE organizations
            SET account_credits_used = COALESCE(
                (
                    SELECT COUNT(*)
                    FROM aws_accounts
                    WHERE aws_accounts.org_id = organizations.id
                      AND aws_accounts.credit_consumed = true
                ),
                0
            )
            """
        )
    )


def downgrade() -> None:
    op.drop_column("aws_accounts", "credit_consumed")
    op.drop_column("organizations", "account_credits_used")
