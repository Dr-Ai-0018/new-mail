"""preserve audit logs when users are deleted

Revision ID: 20260717_06
Revises: 20260712_05
Create Date: 2026-07-17
"""

from __future__ import annotations

from alembic import op


revision = "20260717_06"
down_revision = "20260712_05"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("audit_logs_user_id_fkey", "audit_logs", type_="foreignkey")
    op.create_foreign_key(
        "audit_logs_user_id_fkey",
        "audit_logs",
        "users",
        ["user_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("audit_logs_user_id_fkey", "audit_logs", type_="foreignkey")
    op.create_foreign_key(
        "audit_logs_user_id_fkey",
        "audit_logs",
        "users",
        ["user_id"],
        ["id"],
    )
