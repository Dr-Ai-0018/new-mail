"""Redis-backed delayed email delivery for undo-send."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

from redis.asyncio import Redis
from redis.exceptions import RedisError, WatchError
from sqlalchemy import select

from app.database import get_session_factory
from app.deps import build_jmap_client
from app.models.user import User
from app.redis import get_redis
from app.services.audit import safe_log_audit
from app.services.jmap_client import JMAPClient

logger = logging.getLogger(__name__)

OUTBOX_SCHEDULE_KEY = "kbmail:outbox:scheduled"
OUTBOX_ITEM_PREFIX = "kbmail:outbox:item:"
OUTBOX_STATUS_PREFIX = "kbmail:outbox:status:"
TERMINAL_STATUS_TTL_SECONDS = 24 * 60 * 60
RETRY_DELAY_SECONDS = 5
PROCESSING_LEASE_SECONDS = 5 * 60


class OutboxUnavailableError(RuntimeError):
    """Redis is unavailable, so durable delayed delivery cannot be guaranteed."""


class OutboxAlreadySentError(RuntimeError):
    """The message has already been claimed or sent."""


class OutboxNotFoundError(RuntimeError):
    """The outbox item does not exist or does not belong to the user."""


def _item_key(outbox_id: str) -> str:
    return f"{OUTBOX_ITEM_PREFIX}{outbox_id}"


def _status_key(outbox_id: str) -> str:
    return f"{OUTBOX_STATUS_PREFIX}{outbox_id}"


async def enqueue_delayed_email(
    *,
    outbox_id: str,
    user_id: int,
    send_at: datetime,
    send_payload: dict[str, Any],
    original_message: dict[str, Any],
) -> None:
    redis = get_redis()
    if redis is None:
        raise OutboxUnavailableError

    payload = json.dumps(
        {
            "user_id": user_id,
            "send_payload": send_payload,
            "original_message": original_message,
        },
        separators=(",", ":"),
    )
    try:
        async with redis.pipeline(transaction=True) as pipe:
            pipe.set(_item_key(outbox_id), payload)
            pipe.set(_status_key(outbox_id), "queued")
            pipe.zadd(OUTBOX_SCHEDULE_KEY, {outbox_id: send_at.timestamp()})
            await pipe.execute()
    except RedisError as exc:
        logger.exception("Failed to persist delayed email outbox_id=%s", outbox_id)
        raise OutboxUnavailableError from exc


async def cancel_delayed_email(*, outbox_id: str, user_id: int) -> dict[str, Any]:
    redis = get_redis()
    if redis is None:
        raise OutboxUnavailableError

    status_key = _status_key(outbox_id)
    item_key = _item_key(outbox_id)
    while True:
        try:
            async with redis.pipeline(transaction=True) as pipe:
                await pipe.watch(status_key, item_key)
                status = await pipe.get(status_key)
                raw_payload = await pipe.get(item_key)
                if status in {"processing", "sent"}:
                    raise OutboxAlreadySentError
                if status != "queued" or raw_payload is None:
                    raise OutboxNotFoundError
                payload = json.loads(raw_payload)
                if int(payload["user_id"]) != user_id:
                    raise OutboxNotFoundError

                pipe.multi()
                pipe.zrem(OUTBOX_SCHEDULE_KEY, outbox_id)
                pipe.delete(item_key)
                pipe.set(status_key, "cancelled", ex=TERMINAL_STATUS_TTL_SECONDS)
                await pipe.execute()
                return payload["original_message"]
        except WatchError:
            continue
        except (OutboxAlreadySentError, OutboxNotFoundError):
            raise
        except (RedisError, ValueError, KeyError, TypeError) as exc:
            logger.exception("Failed to cancel delayed email outbox_id=%s", outbox_id)
            raise OutboxUnavailableError from exc


async def _claim_due_email(redis: Redis, now: datetime) -> tuple[str, dict[str, Any]] | None:
    due_ids = await redis.zrangebyscore(OUTBOX_SCHEDULE_KEY, min="-inf", max=now.timestamp(), start=0, num=1)
    if not due_ids:
        return None
    outbox_id = due_ids[0]
    status_key = _status_key(outbox_id)
    item_key = _item_key(outbox_id)

    while True:
        try:
            async with redis.pipeline(transaction=True) as pipe:
                await pipe.watch(status_key, item_key)
                status = await pipe.get(status_key)
                raw_payload = await pipe.get(item_key)
                if status not in {"queued", "processing"} or raw_payload is None:
                    pipe.multi()
                    pipe.zrem(OUTBOX_SCHEDULE_KEY, outbox_id)
                    await pipe.execute()
                    return None
                payload = json.loads(raw_payload)
                pipe.multi()
                pipe.set(status_key, "processing")
                pipe.zadd(
                    OUTBOX_SCHEDULE_KEY,
                    {outbox_id: now.timestamp() + PROCESSING_LEASE_SECONDS},
                )
                await pipe.execute()
                return outbox_id, payload
        except WatchError:
            continue


async def _mark_sent(redis: Redis, outbox_id: str) -> None:
    async with redis.pipeline(transaction=True) as pipe:
        pipe.zrem(OUTBOX_SCHEDULE_KEY, outbox_id)
        pipe.delete(_item_key(outbox_id))
        pipe.set(_status_key(outbox_id), "sent", ex=TERMINAL_STATUS_TTL_SECONDS)
        await pipe.execute()


async def _requeue(redis: Redis, outbox_id: str, retry_at: datetime) -> None:
    async with redis.pipeline(transaction=True) as pipe:
        pipe.set(_status_key(outbox_id), "queued")
        pipe.zadd(OUTBOX_SCHEDULE_KEY, {outbox_id: retry_at.timestamp()})
        await pipe.execute()


async def flush_due_messages(
    *,
    now: datetime | None = None,
    jmap_factory: Callable[[User], JMAPClient] = build_jmap_client,
) -> int:
    """Claim and send every currently due message; return the sent count."""
    redis = get_redis()
    if redis is None:
        return 0
    current_time = now or datetime.now(timezone.utc)
    sent_count = 0

    while True:
        try:
            claimed = await _claim_due_email(redis, current_time)
        except RedisError:
            logger.exception("Failed to claim delayed email")
            return sent_count
        if claimed is None:
            return sent_count

        outbox_id, payload = claimed
        try:
            async with get_session_factory()() as db:
                result = await db.execute(select(User).where(User.id == int(payload["user_id"])))
                user = result.scalar_one_or_none()
                if user is None or not user.is_active:
                    raise RuntimeError("outbox owner missing or inactive")
                jmap = jmap_factory(user)
                send_result = await jmap.send_email(**payload["send_payload"])
                email_id = jmap.extract_sent_email_id(send_result)
                await safe_log_audit(
                    db,
                    action="email.send",
                    detail={
                        "subject": payload["original_message"].get("subject", ""),
                        "to_count": len(payload["original_message"].get("to", [])),
                        "email_id": email_id,
                        "outbox_id": outbox_id,
                    },
                    user_id=user.id,
                    commit=True,
                )
            await _mark_sent(redis, outbox_id)
            sent_count += 1
        except Exception:
            logger.exception("Delayed email send failed outbox_id=%s", outbox_id)
            retry_at = datetime.fromtimestamp(current_time.timestamp() + RETRY_DELAY_SECONDS, tz=timezone.utc)
            try:
                await _requeue(redis, outbox_id, retry_at)
            except RedisError:
                logger.exception("Failed to requeue delayed email outbox_id=%s", outbox_id)
            return sent_count


async def delayed_send_worker(stop_event: asyncio.Event) -> None:
    """Continuously flush persisted Redis work until application shutdown."""
    while not stop_event.is_set():
        await flush_due_messages()
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=0.25)
        except TimeoutError:
            pass
