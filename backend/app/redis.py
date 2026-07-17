"""Redis 连接管理"""

import asyncio
import logging
from contextlib import suppress

import redis.asyncio as aioredis

from app.config import settings

redis_client: aioredis.Redis | None = None
_monitor_task: asyncio.Task[None] | None = None
_monitor_stop: asyncio.Event | None = None
logger = logging.getLogger(__name__)
REDIS_HEALTH_INTERVAL_SECONDS = 5.0
REDIS_RETRY_INITIAL_SECONDS = 0.5
REDIS_RETRY_MAX_SECONDS = 30.0


async def _new_client() -> aioredis.Redis | None:
    candidate = None
    try:
        candidate = aioredis.from_url(settings.redis_url, decode_responses=True)
        await candidate.ping()
        return candidate
    except Exception:
        if candidate is not None:
            with suppress(Exception):
                await candidate.aclose()
        logger.warning("Redis unavailable; background reconnect scheduled", exc_info=True)
        return None


async def _wait_or_stop(stop_event: asyncio.Event, timeout: float) -> None:
    try:
        await asyncio.wait_for(stop_event.wait(), timeout=timeout)
    except TimeoutError:
        pass


async def _redis_monitor(stop_event: asyncio.Event) -> None:
    global redis_client

    retry_delay = REDIS_RETRY_INITIAL_SECONDS
    while not stop_event.is_set():
        if redis_client is None:
            client = await _new_client()
            if client is None:
                await _wait_or_stop(stop_event, retry_delay)
                retry_delay = min(retry_delay * 2, REDIS_RETRY_MAX_SECONDS)
                continue
            redis_client = client
            retry_delay = REDIS_RETRY_INITIAL_SECONDS
            logger.info("Redis connection restored")
        else:
            try:
                await redis_client.ping()
            except Exception:
                failed_client = redis_client
                redis_client = None
                with suppress(Exception):
                    await failed_client.aclose()
                logger.warning("Redis connection lost; reconnecting", exc_info=True)
                continue
        await _wait_or_stop(stop_event, REDIS_HEALTH_INTERVAL_SECONDS)


async def init_redis() -> None:
    global redis_client, _monitor_task, _monitor_stop

    if _monitor_task is not None and not _monitor_task.done():
        return
    redis_client = await _new_client()
    _monitor_stop = asyncio.Event()
    _monitor_task = asyncio.create_task(_redis_monitor(_monitor_stop))


async def close_redis() -> None:
    global redis_client, _monitor_task, _monitor_stop

    if _monitor_stop is not None:
        _monitor_stop.set()
    if _monitor_task is not None:
        await _monitor_task
    _monitor_task = None
    _monitor_stop = None
    if redis_client is not None:
        await redis_client.aclose()
        redis_client = None


def get_redis() -> aioredis.Redis | None:
    return redis_client
