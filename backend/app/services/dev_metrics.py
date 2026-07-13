"""Redis-backed developer API counters and recent request logs."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone

from app.redis import get_redis
from app.services.dev_auth import DevAuthContext

logger = logging.getLogger(__name__)
METRIC_TTL_SECONDS = 32 * 24 * 60 * 60
LOG_TTL_SECONDS = 7 * 24 * 60 * 60
LOG_LIMIT = 1000


def _day(value: datetime) -> str:
    return value.astimezone(timezone.utc).date().isoformat()


def _metric_int(row: dict, field: str) -> int:
    return int(row.get(field, row.get(field.encode(), 0)))


async def record_dev_request(
    context: DevAuthContext,
    *,
    method: str,
    path: str,
    status: int,
    latency_ms: float,
) -> None:
    redis = get_redis()
    if redis is None:
        return
    now = datetime.now(timezone.utc)
    day = _day(now)
    error = int(status >= 400)
    entry = json.dumps(
        {
            "timestamp": now.isoformat(),
            "method": method,
            "path": path,
            "status": status,
            "latencyMs": round(latency_ms, 2),
            "tokenPrefix": context.token_prefix,
        },
        separators=(",", ":"),
    )
    try:
        pipe = redis.pipeline(transaction=False)
        for key in (
            f"dev-metrics:global:{day}",
            f"dev-metrics:user:{context.user_id}:{day}",
            f"dev-metrics:token:{context.token_id}:{day}",
        ):
            pipe.hincrby(key, "requests", 1)
            if error:
                pipe.hincrby(key, "errors", 1)
            pipe.expire(key, METRIC_TTL_SECONDS)
        for key in ("dev-logs:global", f"dev-logs:user:{context.user_id}"):
            pipe.lpush(key, entry)
            pipe.ltrim(key, 0, LOG_LIMIT - 1)
            pipe.expire(key, LOG_TTL_SECONDS)
        await pipe.execute()
    except Exception:
        logger.exception("Failed to record developer API metrics")


async def record_dev_send(user_id: int) -> None:
    redis = get_redis()
    if redis is None:
        return
    day = _day(datetime.now(timezone.utc))
    try:
        pipe = redis.pipeline(transaction=False)
        for key in (f"dev-metrics:global:{day}", f"dev-metrics:user:{user_id}:{day}"):
            pipe.hincrby(key, "sent", 1)
            pipe.expire(key, METRIC_TTL_SECONDS)
        await pipe.execute()
    except Exception:
        logger.exception("Failed to record developer send metric")


async def get_dev_overview(
    *,
    user_id: int | None = None,
    token_id: int | None = None,
    days: int = 7,
) -> dict:
    today = datetime.now(timezone.utc)
    dates = [_day(today - timedelta(days=offset)) for offset in reversed(range(days))]
    redis = get_redis()
    rows: list[dict] = []
    if redis is not None:
        try:
            if token_id is not None:
                prefix = f"dev-metrics:token:{token_id}"
            elif user_id is not None:
                prefix = f"dev-metrics:user:{user_id}"
            else:
                prefix = "dev-metrics:global"
            pipe = redis.pipeline(transaction=False)
            for date in dates:
                pipe.hgetall(f"{prefix}:{date}")
            rows = await pipe.execute()
        except Exception:
            logger.exception("Failed to read developer API metrics")
    if not rows:
        rows = [{} for _ in dates]

    daily = []
    for date, row in zip(dates, rows, strict=True):
        calls = _metric_int(row, "requests")
        errors = _metric_int(row, "errors")
        sent = _metric_int(row, "sent")
        daily.append(
            {
                "date": date,
                "apiCalls": calls,
                "errors": errors,
                "sent": sent,
                "errorRate": round(errors / calls, 4) if calls else 0.0,
            }
        )
    calls = sum(item["apiCalls"] for item in daily)
    errors = sum(item["errors"] for item in daily)
    return {
        "apiCalls": calls,
        "errors": errors,
        "sent": sum(item["sent"] for item in daily),
        "errorRate": round(errors / calls, 4) if calls else 0.0,
        "daily": daily,
    }


async def get_dev_logs(*, user_id: int | None = None, limit: int = 100) -> list[dict]:
    redis = get_redis()
    if redis is None:
        return []
    key = f"dev-logs:user:{user_id}" if user_id is not None else "dev-logs:global"
    try:
        values = await redis.lrange(key, 0, limit - 1)
        return [json.loads(value) for value in values]
    except Exception:
        logger.exception("Failed to read developer API logs")
        return []
