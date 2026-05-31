"""Redis 连接管理"""

import logging

import redis.asyncio as aioredis

from app.config import settings

redis_client: aioredis.Redis | None = None
logger = logging.getLogger(__name__)


async def init_redis() -> None:
    global redis_client

    try:
        client = aioredis.from_url(settings.redis_url, decode_responses=True)
        await client.ping()
        redis_client = client
    except Exception:
        redis_client = None
        logger.warning("Redis unavailable, fallback to no-cache mode", exc_info=True)


async def close_redis() -> None:
    global redis_client

    if redis_client is not None:
        await redis_client.aclose()
        redis_client = None


def get_redis() -> aioredis.Redis | None:
    return redis_client
