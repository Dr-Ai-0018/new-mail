"""系统配置读写辅助"""

from __future__ import annotations

import logging
import time

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import database
from app.models.system_config import SystemConfig
from app.redis import get_redis

logger = logging.getLogger(__name__)
RATE_LIMIT_MULTIPLIER_CACHE_TTL = 30
RATE_LIMIT_MULTIPLIER_REDIS_KEY = "system_config:rate_limit_multiplier"
_rate_limit_multiplier_cache: tuple[float, float] | None = None

DEFAULT_SYSTEM_CONFIG: dict[str, bool | float | int] = {
    "registration_enabled": True,
    "rate_limit_multiplier": 1.0,
    "developer_application_cooldown_days": 7,
    "dev_api_rate_limit_per_minute": 120,
    "developer_send_limit_per_hour": 30,
}


async def get_system_config_map(db: AsyncSession) -> dict[str, bool | float | int]:
    result = await db.execute(select(SystemConfig))
    rows = result.scalars().all()
    merged = dict(DEFAULT_SYSTEM_CONFIG)
    for row in rows:
        merged[row.key] = row.value
    return merged


async def get_system_config_rows(db: AsyncSession) -> dict[str, SystemConfig]:
    result = await db.execute(select(SystemConfig))
    return {row.key: row for row in result.scalars().all()}


def clear_system_config_cache() -> None:
    global _rate_limit_multiplier_cache
    _rate_limit_multiplier_cache = None


def _normalize_rate_limit_multiplier(value: object) -> float:
    try:
        multiplier = float(value)
    except (TypeError, ValueError):
        return 1.0
    if multiplier <= 0:
        return 1.0
    return multiplier


async def get_rate_limit_multiplier() -> float:
    global _rate_limit_multiplier_cache

    now = time.monotonic()
    if _rate_limit_multiplier_cache is not None:
        cached_value, expires_at = _rate_limit_multiplier_cache
        if now < expires_at:
            return cached_value

    multiplier = 1.0
    found_in_redis = False
    redis_client = get_redis()
    if redis_client is not None:
        try:
            cached = await redis_client.get(RATE_LIMIT_MULTIPLIER_REDIS_KEY)
        except Exception:
            logger.exception("Failed to read cached rate limit multiplier from Redis")
        else:
            if cached is not None:
                multiplier = _normalize_rate_limit_multiplier(cached)
                found_in_redis = True

    if not found_in_redis:
        try:
            async with database.get_session_factory()() as session:
                config_map = await get_system_config_map(session)
        except Exception:
            logger.exception("Failed to load rate limit multiplier from database")
        else:
            multiplier = _normalize_rate_limit_multiplier(config_map.get("rate_limit_multiplier", 1.0))
            if redis_client is not None:
                try:
                    await redis_client.set(
                        RATE_LIMIT_MULTIPLIER_REDIS_KEY,
                        multiplier,
                        ex=max(RATE_LIMIT_MULTIPLIER_CACHE_TTL * 10, 300),
                    )
                except Exception:
                    logger.exception("Failed to warm Redis rate limit multiplier cache from database")

    _rate_limit_multiplier_cache = (multiplier, now + RATE_LIMIT_MULTIPLIER_CACHE_TTL)
    return multiplier


async def set_rate_limit_multiplier_cache(value: object) -> float:
    global _rate_limit_multiplier_cache

    multiplier = _normalize_rate_limit_multiplier(value)
    _rate_limit_multiplier_cache = (
        multiplier,
        time.monotonic() + RATE_LIMIT_MULTIPLIER_CACHE_TTL,
    )

    redis_client = get_redis()
    if redis_client is not None:
        try:
            await redis_client.set(
                RATE_LIMIT_MULTIPLIER_REDIS_KEY,
                multiplier,
                ex=max(RATE_LIMIT_MULTIPLIER_CACHE_TTL * 10, 300),
            )
        except Exception:
            logger.exception("Failed to store cached rate limit multiplier in Redis")

    return multiplier
