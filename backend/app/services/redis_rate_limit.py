"""Shared atomic Redis fixed-window counter."""

from __future__ import annotations

from dataclasses import dataclass

from redis.asyncio import Redis
from redis.exceptions import WatchError


@dataclass(frozen=True)
class RateLimitCounter:
    count: int
    ttl_ms: int


async def increment_fixed_window(
    redis: Redis,
    key: str,
    window_seconds: int,
) -> RateLimitCounter:
    """Increment a fixed-window counter and guarantee it has a TTL atomically."""
    window_ms = window_seconds * 1000
    while True:
        try:
            async with redis.pipeline(transaction=True) as pipe:
                await pipe.watch(key)
                raw_count = await pipe.get(key)
                ttl_ms = int(await pipe.pttl(key))
                current = int(raw_count) if raw_count is not None else 0
                next_count = current + 1

                pipe.multi()
                if raw_count is None:
                    pipe.set(key, next_count, px=window_ms)
                    ttl_ms = window_ms
                else:
                    pipe.incr(key)
                    if ttl_ms < 0:
                        pipe.pexpire(key, window_ms)
                        ttl_ms = window_ms
                await pipe.execute()
                return RateLimitCounter(count=next_count, ttl_ms=max(1, ttl_ms))
        except WatchError:
            continue
