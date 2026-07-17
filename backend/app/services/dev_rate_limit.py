"""Rate limits with the stable Dev API error contract."""

from __future__ import annotations

import logging

from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession

from app.exceptions import DevApiError
from app.redis import get_redis
from app.services.dev_auth import DevAuthContext
from app.services.redis_rate_limit import RateLimitCounter, increment_fixed_window
from app.services.system_config import get_system_config_map

logger = logging.getLogger(__name__)


def _positive_int(value: object, default: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return default
    return parsed if parsed > 0 else default


async def _configured_limit(
    db: AsyncSession,
    key: str,
    user_id: int,
    default: int,
) -> int:
    config = await get_system_config_map(db)
    return _positive_int(config.get(f"{key}:{user_id}", config.get(key, default)), default)


async def _increment(
    key: str,
    window_seconds: int,
    *,
    fail_closed: bool,
) -> RateLimitCounter | None:
    redis = get_redis()
    if redis is None:
        if fail_closed:
            raise DevApiError("rate_limited", "Rate limit service unavailable", 503)
        return None
    try:
        return await increment_fixed_window(redis, key, window_seconds)
    except RedisError as exc:
        logger.exception("Developer rate limit failed for %s", key)
        if fail_closed:
            raise DevApiError("rate_limited", "Rate limit service unavailable", 503) from exc
        return None


async def enforce_dev_request_limit(context: DevAuthContext, db: AsyncSession) -> None:
    limit = await _configured_limit(db, "dev_api_rate_limit_per_minute", context.user_id, 120)
    counter = await _increment(f"dev-rate:{context.token_id}", 60, fail_closed=False)
    if counter is not None and counter.count > limit:
        retry_after = str(max(1, (counter.ttl_ms + 999) // 1000))
        raise DevApiError(
            "rate_limited",
            "API rate limit exceeded",
            429,
            {"Retry-After": retry_after},
        )


async def enforce_developer_send_limit(context: DevAuthContext, db: AsyncSession) -> None:
    limit = await _configured_limit(db, "developer_send_limit_per_hour", context.user_id, 30)
    counter = await _increment(f"dev-send:{context.user_id}", 3600, fail_closed=True)
    if counter is not None and counter.count > limit:
        retry_after = str(max(1, (counter.ttl_ms + 999) // 1000))
        raise DevApiError(
            "rate_limited",
            "Developer send limit exceeded",
            429,
            {"Retry-After": retry_after},
        )
