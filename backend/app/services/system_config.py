"""系统配置读写辅助"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.system_config import SystemConfig

DEFAULT_SYSTEM_CONFIG: dict[str, bool | int | float] = {
    "registration_enabled": True,
    "default_quota_mb": 1024,
    "rate_limit_multiplier": 1.0,
}


async def get_system_config_map(db: AsyncSession) -> dict[str, bool | int | float]:
    result = await db.execute(select(SystemConfig))
    rows = result.scalars().all()
    merged = dict(DEFAULT_SYSTEM_CONFIG)
    for row in rows:
        merged[row.key] = row.value
    return merged


async def get_system_config_rows(db: AsyncSession) -> dict[str, SystemConfig]:
    result = await db.execute(select(SystemConfig))
    return {row.key: row for row in result.scalars().all()}
