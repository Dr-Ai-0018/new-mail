"""Redis-backed delayed email delivery for undo-send."""

from __future__ import annotations

import asyncio
import json
import logging
import secrets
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
OUTBOX_PROCESSING_KEY = "kbmail:outbox:processing"
OUTBOX_ITEM_PREFIX = "kbmail:outbox:item:"
OUTBOX_STATUS_PREFIX = "kbmail:outbox:status:"
TERMINAL_STATUS_TTL_SECONDS = 24 * 60 * 60
UNCERTAIN_STATUS_TTL_SECONDS = 7 * 24 * 60 * 60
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


async def get_outbox_metrics() -> dict[str, int | str]:
    """Return a payload-free operational snapshot for the delayed outbox."""
    redis = get_redis()
    if redis is None:
        return {
            "status": "unavailable",
            "pending": 0,
            "processing": 0,
            "uncertain": 0,
            "failed": 0,
        }

    try:
        status_keys = [key async for key in redis.scan_iter(match=f"{OUTBOX_STATUS_PREFIX}*")]
        statuses = await redis.mget(status_keys) if status_keys else []
        return {
            "status": "healthy",
            "pending": int(await redis.zcard(OUTBOX_SCHEDULE_KEY)),
            "processing": int(await redis.zcard(OUTBOX_PROCESSING_KEY)),
            "uncertain": sum(value == "uncertain" for value in statuses),
            "failed": sum(value == "failed" for value in statuses),
        }
    except RedisError:
        logger.exception("Failed to read delayed outbox metrics")
        return {
            "status": "unavailable",
            "pending": 0,
            "processing": 0,
            "uncertain": 0,
            "failed": 0,
        }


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
            "version": 2,
            "state": "queued",
            "attempts": 0,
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
                if status in {"processing", "claimed", "sending", "sent", "uncertain", "failed"}:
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
    """Atomically move one due queued item into a side-effect-free claimed state."""
    while True:
        due_ids = await redis.zrangebyscore(
            OUTBOX_SCHEDULE_KEY,
            min="-inf",
            max=now.timestamp(),
            start=0,
            num=1,
        )
        if not due_ids:
            return None
        outbox_id = due_ids[0]
        status_key = _status_key(outbox_id)
        item_key = _item_key(outbox_id)

        try:
            async with redis.pipeline(transaction=True) as pipe:
                await pipe.watch(status_key, item_key)
                status = await pipe.get(status_key)
                raw_payload = await pipe.get(item_key)
                if status != "queued" or raw_payload is None:
                    pipe.multi()
                    pipe.zrem(OUTBOX_SCHEDULE_KEY, outbox_id)
                    await pipe.execute()
                    continue
                try:
                    payload = json.loads(raw_payload)
                    if not isinstance(payload, dict):
                        raise ValueError("outbox payload must be an object")
                except (json.JSONDecodeError, TypeError, ValueError):
                    pipe.multi()
                    pipe.zrem(OUTBOX_SCHEDULE_KEY, outbox_id)
                    pipe.delete(item_key)
                    pipe.set(status_key, "failed", ex=TERMINAL_STATUS_TTL_SECONDS)
                    await pipe.execute()
                    logger.error("Discarded unreadable delayed email outbox_id=%s", outbox_id)
                    continue

                claim_token = secrets.token_hex(16)
                payload.update(
                    {
                        "version": 2,
                        "state": "claimed",
                        "claim_token": claim_token,
                        "claimed_at": now.isoformat(),
                    }
                )
                pipe.multi()
                pipe.set(item_key, json.dumps(payload, separators=(",", ":")))
                pipe.set(status_key, "claimed")
                pipe.zrem(OUTBOX_SCHEDULE_KEY, outbox_id)
                pipe.zadd(
                    OUTBOX_PROCESSING_KEY,
                    {outbox_id: now.timestamp() + PROCESSING_LEASE_SECONDS},
                )
                await pipe.execute()
                return outbox_id, payload
        except WatchError:
            continue


async def _transition_to_sending(
    redis: Redis,
    outbox_id: str,
    payload: dict[str, Any],
    now: datetime,
) -> dict[str, Any]:
    status_key = _status_key(outbox_id)
    item_key = _item_key(outbox_id)
    while True:
        try:
            async with redis.pipeline(transaction=True) as pipe:
                await pipe.watch(status_key, item_key)
                status = await pipe.get(status_key)
                raw_payload = await pipe.get(item_key)
                if status != "claimed" or raw_payload is None:
                    raise OutboxAlreadySentError
                current = json.loads(raw_payload)
                if current.get("claim_token") != payload.get("claim_token"):
                    raise OutboxAlreadySentError
                current.update(
                    {
                        "state": "sending",
                        "attempts": int(current.get("attempts", 0)) + 1,
                        "sending_at": now.isoformat(),
                    }
                )
                pipe.multi()
                pipe.set(item_key, json.dumps(current, separators=(",", ":")))
                pipe.set(status_key, "sending")
                pipe.zadd(
                    OUTBOX_PROCESSING_KEY,
                    {outbox_id: now.timestamp() + PROCESSING_LEASE_SECONDS},
                )
                await pipe.execute()
                return current
        except WatchError:
            continue


async def _mark_sent(redis: Redis, outbox_id: str) -> None:
    async with redis.pipeline(transaction=True) as pipe:
        pipe.zrem(OUTBOX_SCHEDULE_KEY, outbox_id)
        pipe.zrem(OUTBOX_PROCESSING_KEY, outbox_id)
        pipe.delete(_item_key(outbox_id))
        pipe.set(_status_key(outbox_id), "sent", ex=TERMINAL_STATUS_TTL_SECONDS)
        await pipe.execute()


async def _mark_terminal(
    redis: Redis,
    outbox_id: str,
    payload: dict[str, Any],
    *,
    state: str,
    error_code: str,
    now: datetime,
) -> None:
    payload.update(
        {
            "state": state,
            "last_error_code": error_code,
            "failed_at": now.isoformat(),
        }
    )
    ttl = UNCERTAIN_STATUS_TTL_SECONDS if state == "uncertain" else TERMINAL_STATUS_TTL_SECONDS
    async with redis.pipeline(transaction=True) as pipe:
        pipe.zrem(OUTBOX_SCHEDULE_KEY, outbox_id)
        pipe.zrem(OUTBOX_PROCESSING_KEY, outbox_id)
        pipe.set(
            _item_key(outbox_id),
            json.dumps(payload, separators=(",", ":")),
            ex=ttl,
        )
        pipe.set(_status_key(outbox_id), state, ex=ttl)
        await pipe.execute()


async def _recover_expired_processing(redis: Redis, now: datetime) -> None:
    expired_ids = await redis.zrangebyscore(
        OUTBOX_PROCESSING_KEY,
        min="-inf",
        max=now.timestamp(),
    )
    for outbox_id in expired_ids:
        status_key = _status_key(outbox_id)
        item_key = _item_key(outbox_id)
        while True:
            try:
                async with redis.pipeline(transaction=True) as pipe:
                    await pipe.watch(status_key, item_key)
                    status = await pipe.get(status_key)
                    raw_payload = await pipe.get(item_key)
                    if raw_payload is None:
                        pipe.multi()
                        pipe.zrem(OUTBOX_PROCESSING_KEY, outbox_id)
                        await pipe.execute()
                        break
                    payload = json.loads(raw_payload)
                    pipe.multi()
                    pipe.zrem(OUTBOX_PROCESSING_KEY, outbox_id)
                    if status == "claimed":
                        payload["state"] = "queued"
                        payload.pop("claim_token", None)
                        pipe.set(item_key, json.dumps(payload, separators=(",", ":")))
                        pipe.set(status_key, "queued")
                        pipe.zadd(OUTBOX_SCHEDULE_KEY, {outbox_id: now.timestamp()})
                    elif status == "sending":
                        payload.update(
                            {
                                "state": "uncertain",
                                "last_error_code": "worker_interrupted",
                                "failed_at": now.isoformat(),
                            }
                        )
                        pipe.set(
                            item_key,
                            json.dumps(payload, separators=(",", ":")),
                            ex=UNCERTAIN_STATUS_TTL_SECONDS,
                        )
                        pipe.set(
                            status_key,
                            "uncertain",
                            ex=UNCERTAIN_STATUS_TTL_SECONDS,
                        )
                    await pipe.execute()
                    break
            except WatchError:
                continue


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

    try:
        await _recover_expired_processing(redis, current_time)
    except (RedisError, ValueError, TypeError):
        logger.exception("Failed to recover delayed email claims")
        return 0

    while True:
        try:
            claimed = await _claim_due_email(redis, current_time)
        except RedisError:
            logger.exception("Failed to claim delayed email")
            return sent_count
        if claimed is None:
            return sent_count

        outbox_id, payload = claimed
        payload_started_sending = False
        try:
            async with get_session_factory()() as db:
                result = await db.execute(select(User).where(User.id == int(payload["user_id"])))
                user = result.scalar_one_or_none()
                if user is None or not user.is_active:
                    await _mark_terminal(
                        redis,
                        outbox_id,
                        payload,
                        state="failed",
                        error_code="owner_inactive",
                        now=current_time,
                    )
                    logger.warning("Delayed email owner inactive outbox_id=%s", outbox_id)
                    continue
                payload = await _transition_to_sending(redis, outbox_id, payload, current_time)
                payload_started_sending = True
                jmap = jmap_factory(user)
                send_result = await jmap.send_email(**payload["send_payload"])
                email_id = jmap.extract_sent_email_id(send_result)
                await _mark_sent(redis, outbox_id)
                sent_count += 1
                try:
                    await safe_log_audit(
                        db,
                        action="email.send",
                        detail={
                            "subject": payload["original_message"].get("subject", ""),
                            "to_count": len(payload["original_message"].get("to", [])),
                            "cc_count": len(payload["original_message"].get("cc", [])),
                            "bcc_count": len(payload["original_message"].get("bcc", [])),
                            "email_id": email_id,
                            "outbox_id": outbox_id,
                        },
                        user_id=user.id,
                        commit=True,
                    )
                except Exception:
                    logger.exception("Delayed email audit failed outbox_id=%s", outbox_id)
        except Exception as exc:
            logger.exception("Delayed email send failed outbox_id=%s", outbox_id)
            try:
                await _mark_terminal(
                    redis,
                    outbox_id,
                    payload,
                    state="uncertain" if payload_started_sending else "failed",
                    error_code=type(exc).__name__,
                    now=current_time,
                )
            except RedisError:
                logger.exception("Failed to persist delayed email failure outbox_id=%s", outbox_id)
            continue


async def delayed_send_worker(stop_event: asyncio.Event) -> None:
    """Continuously flush persisted Redis work until application shutdown."""
    while not stop_event.is_set():
        await flush_due_messages()
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=0.25)
        except TimeoutError:
            pass
