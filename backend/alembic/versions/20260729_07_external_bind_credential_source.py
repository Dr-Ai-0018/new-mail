"""record whether a local account owns its upstream credential lifecycle

Revision ID: 20260729_07
Revises: 20260717_06
Create Date: 2026-07-29
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260729_07"
down_revision = "20260717_06"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "credential_source",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'managed'"),
        ),
    )
    op.create_check_constraint(
        "ck_users_credential_source",
        "users",
        "credential_source IN ('managed', 'external_bind')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_users_credential_source", "users", type_="check")
    op.drop_column("users", "credential_source")
