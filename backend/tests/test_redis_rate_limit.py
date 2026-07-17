from __future__ import annotations

import asyncio

import pytest

from app.services.redis_rate_limit import increment_fixed_window


@pytest.mark.asyncio
async def test_fixed_window_counter_sets_and_preserves_ttl(fake_redis):
    first = await increment_fixed_window(fake_redis, "rl:test", 60)
    second = await increment_fixed_window(fake_redis, "rl:test", 60)

    assert first.count == 1
    assert second.count == 2
    assert 0 < second.ttl_ms <= first.ttl_ms <= 60_000


@pytest.mark.asyncio
async def test_fixed_window_counter_repairs_legacy_key_without_ttl(fake_redis):
    await fake_redis.set("rl:legacy", 7)

    counter = await increment_fixed_window(fake_redis, "rl:legacy", 30)

    assert counter.count == 8
    assert 0 < await fake_redis.pttl("rl:legacy") <= 30_000


@pytest.mark.asyncio
async def test_fixed_window_counter_is_concurrency_safe(fake_redis):
    results = await asyncio.gather(
        *(increment_fixed_window(fake_redis, "rl:concurrent", 60) for _ in range(20))
    )

    assert sorted(item.count for item in results) == list(range(1, 21))
    assert int(await fake_redis.get("rl:concurrent")) == 20
    assert await fake_redis.pttl("rl:concurrent") > 0
