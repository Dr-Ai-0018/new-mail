"""数据库 schema 启动前对齐与校验"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, text

from app.config import settings
from app.database import engine

logger = logging.getLogger(__name__)
BASELINE_REVISION = "20260531_01"
INITIAL_USERS_COLUMNS = {
    "id",
    "username",
    "email",
    "display_name",
    "hashed_password",
    "stalwart_username",
    "encrypted_app_password",
    "is_active",
    "is_admin",
    "created_at",
    "updated_at",
}


def _alembic_config() -> Config:
    backend_dir = Path(__file__).resolve().parents[1]
    return Config(str(backend_dir / "alembic.ini"))


async def _inspect_schema_state() -> tuple[set[str], str | None]:
    async with engine.connect() as conn:
        def inspect_sync(sync_conn):
            inspector = inspect(sync_conn)
            tables = set(inspector.get_table_names())
            revision = None
            if "alembic_version" in tables:
                revision = sync_conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one_or_none()
            return tables, revision

        return await conn.run_sync(inspect_sync)


async def _is_legacy_users_schema() -> bool:
    async with engine.connect() as conn:
        def inspect_sync(sync_conn):
            inspector = inspect(sync_conn)
            tables = set(inspector.get_table_names())
            if "alembic_version" in tables or "users" not in tables:
                return False
            columns = {column["name"] for column in inspector.get_columns("users")}
            return INITIAL_USERS_COLUMNS.issubset(columns)

        return await conn.run_sync(inspect_sync)


async def _run_alembic(fn) -> None:
    await asyncio.to_thread(fn)


async def ensure_database_schema() -> None:
    config = _alembic_config()
    script = ScriptDirectory.from_config(config)
    head_revision = script.get_current_head()
    tables, current_revision = await _inspect_schema_state()

    if current_revision == head_revision:
        return

    if current_revision is None and "users" in tables:
        if not settings.allow_legacy_db_bootstrap or not settings.debug or settings.is_production:
            raise RuntimeError(
                "检测到 legacy 数据库但未记录 Alembic 版本。"
                "请先执行 `alembic stamp 20260531_01 && alembic upgrade head`。"
            )
        if not await _is_legacy_users_schema():
            raise RuntimeError("检测到未受支持的 legacy 数据库结构，请手动处理 Alembic 基线。")
        logger.warning("Detected legacy users table without alembic_version; stamping baseline %s", BASELINE_REVISION)
        await _run_alembic(lambda: command.stamp(config, BASELINE_REVISION))
        current_revision = BASELINE_REVISION

    if current_revision != head_revision:
        if settings.auto_migrate_on_startup and settings.debug and not settings.is_production:
            logger.info("Upgrading database schema from %s to %s", current_revision, head_revision)
            await _run_alembic(lambda: command.upgrade(config, "head"))
            return
        raise RuntimeError(
            f"数据库 schema 未同步到最新版本（当前: {current_revision}, 目标: {head_revision}）。"
            "请执行 `alembic upgrade head` 后再启动服务。"
        )
