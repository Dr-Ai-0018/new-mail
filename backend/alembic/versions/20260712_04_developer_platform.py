"""developer platform foundation

Revision ID: 20260712_04
Revises: 20260601_03
Create Date: 2026-07-12
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260712_04"
down_revision = "20260601_03"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "developer_profiles",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="active"),
        sa.Column("mailbox_quota", sa.Integer(), nullable=False),
        sa.Column("approved_by", sa.Integer(), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("note", sa.Text(), nullable=False, server_default=""),
        sa.ForeignKeyConstraint(["approved_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id"),
    )
    op.create_index(op.f("ix_developer_profiles_status"), "developer_profiles", ["status"])
    op.create_index(op.f("ix_developer_profiles_user_id"), "developer_profiles", ["user_id"])

    op.create_table(
        "developer_applications",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("requested_quota", sa.Integer(), nullable=False, server_default="10"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("reviewed_by", sa.Integer(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_note", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["reviewed_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_developer_applications_created_at"), "developer_applications", ["created_at"])
    op.create_index(op.f("ix_developer_applications_status"), "developer_applications", ["status"])
    op.create_index(op.f("ix_developer_applications_user_id"), "developer_applications", ["user_id"])
    op.create_index(
        "uq_developer_applications_pending_user",
        "developer_applications",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("status = 'pending'"),
        sqlite_where=sa.text("status = 'pending'"),
    )

    op.create_table(
        "managed_mailboxes",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("owner_user_id", sa.Integer(), nullable=False),
        sa.Column("address", sa.String(length=255), nullable=False),
        sa.Column("stalwart_username", sa.String(length=64), nullable=False),
        sa.Column("encrypted_app_password", sa.LargeBinary(), nullable=False),
        sa.Column("label", sa.String(length=128), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="active"),
        sa.Column("created_via", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("address"),
        sa.UniqueConstraint("stalwart_username"),
    )
    op.create_index(op.f("ix_managed_mailboxes_address"), "managed_mailboxes", ["address"])
    op.create_index(op.f("ix_managed_mailboxes_owner_user_id"), "managed_mailboxes", ["owner_user_id"])
    op.create_index(op.f("ix_managed_mailboxes_status"), "managed_mailboxes", ["status"])

    op.create_table(
        "api_tokens",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("prefix", sa.String(length=16), nullable=False),
        sa.Column("scopes", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index(op.f("ix_api_tokens_prefix"), "api_tokens", ["prefix"])
    op.create_index(op.f("ix_api_tokens_token_hash"), "api_tokens", ["token_hash"])
    op.create_index(op.f("ix_api_tokens_user_id"), "api_tokens", ["user_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_api_tokens_user_id"), table_name="api_tokens")
    op.drop_index(op.f("ix_api_tokens_token_hash"), table_name="api_tokens")
    op.drop_index(op.f("ix_api_tokens_prefix"), table_name="api_tokens")
    op.drop_table("api_tokens")
    op.drop_index(op.f("ix_managed_mailboxes_status"), table_name="managed_mailboxes")
    op.drop_index(op.f("ix_managed_mailboxes_owner_user_id"), table_name="managed_mailboxes")
    op.drop_index(op.f("ix_managed_mailboxes_address"), table_name="managed_mailboxes")
    op.drop_table("managed_mailboxes")
    op.drop_index("uq_developer_applications_pending_user", table_name="developer_applications")
    op.drop_index(op.f("ix_developer_applications_user_id"), table_name="developer_applications")
    op.drop_index(op.f("ix_developer_applications_status"), table_name="developer_applications")
    op.drop_index(op.f("ix_developer_applications_created_at"), table_name="developer_applications")
    op.drop_table("developer_applications")
    op.drop_index(op.f("ix_developer_profiles_user_id"), table_name="developer_profiles")
    op.drop_index(op.f("ix_developer_profiles_status"), table_name="developer_profiles")
    op.drop_table("developer_profiles")
