"""Refresh token 存储与吊销"""

import logging
from datetime import datetime, timezone

from fastapi import HTTPException
from redis.exceptions import RedisError
from sqlalchemy import update

from app.config import settings
from app.logging_utils import format_log_fields
from app.redis import get_redis
from app.security.jwt import decode_token

logger = logging.getLogger(__name__)


def _refresh_key(user_id: int, jti: str) -> str:
    return f"refresh:{user_id}:{jti}"


def _session_key(user_id: int, session_id: str) -> str:
    return f"refresh-session:{user_id}:{session_id}"


async def _mark_user_sessions_revoked(user_id: int) -> None:
    try:
        from app import database
        from app.models.user_session import UserSession

        async with database.get_session_factory()() as session:
            await session.execute(
                update(UserSession)
                .where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
                .values(revoked_at=datetime.now(timezone.utc))
                .execution_options(synchronize_session=False)
            )
            await session.commit()
    except Exception:
        logger.exception(
            "token_store %s",
            format_log_fields(
                action="mark_user_sessions_revoked",
                user_id=user_id,
                outcome="database_error",
            ),
        )


def require_redis_client():
    redis_client = get_redis()
    if redis_client is None:
        raise HTTPException(status_code=503, detail="认证服务暂时不可用，请稍后重试")
    return redis_client


async def store_refresh_token(user_id: int, token: str) -> None:
    redis_client = require_redis_client()

    payload = decode_token(token)
    jti = payload.get("jti")
    if not jti:
        return
    session_id = payload.get("sid")
    try:
        refresh_key = _refresh_key(user_id, jti)
        if session_id:
            async with redis_client.pipeline(transaction=True) as pipe:
                pipe.set(refresh_key, token, ex=settings.refresh_token_ttl_seconds)
                pipe.set(
                    _session_key(user_id, session_id),
                    refresh_key,
                    ex=settings.refresh_token_ttl_seconds,
                )
                await pipe.execute()
        else:
            await redis_client.set(refresh_key, token, ex=settings.refresh_token_ttl_seconds)
    except RedisError as exc:
        logger.exception(
            "token_store %s",
            format_log_fields(
                action="store_refresh_token",
                user_id=user_id,
                jti=jti,
                outcome="redis_error",
            ),
        )
        raise HTTPException(status_code=503, detail="认证服务暂时不可用，请稍后重试") from exc


async def refresh_token_exists(user_id: int, token: str) -> bool:
    redis_client = get_redis()
    if redis_client is None:
        logger.warning(
            "token_store %s",
            format_log_fields(
                action="refresh_token_exists",
                user_id=user_id,
                outcome="redis_unavailable",
            ),
        )
        return False

    payload = decode_token(token)
    jti = payload.get("jti")
    if not jti:
        return False
    try:
        return await redis_client.exists(_refresh_key(user_id, jti)) == 1
    except RedisError:
        logger.exception(
            "token_store %s",
            format_log_fields(
                action="refresh_token_exists",
                user_id=user_id,
                jti=jti,
                outcome="redis_error",
            ),
        )
        return False


async def revoke_refresh_tokens(user_id: int, fail_closed: bool = True) -> bool:
    await _mark_user_sessions_revoked(user_id)
    redis_client = get_redis()
    if redis_client is None:
        if fail_closed:
            raise HTTPException(status_code=503, detail="认证服务暂时不可用，请稍后重试")
        logger.warning(
            "token_store %s",
            format_log_fields(
                action="revoke_refresh_tokens",
                user_id=user_id,
                outcome="redis_unavailable",
                fail_closed=fail_closed,
            ),
        )
        return False

    keys: list[str] = []
    try:
        async for key in redis_client.scan_iter(match=f"refresh:{user_id}:*"):
            keys.append(key)
        async for key in redis_client.scan_iter(match=f"refresh-session:{user_id}:*"):
            keys.append(key)
        if keys:
            await redis_client.delete(*keys)
        return True
    except RedisError as exc:
        logger.exception(
            "token_store %s",
            format_log_fields(
                action="revoke_refresh_tokens",
                user_id=user_id,
                keys_found=len(keys),
                outcome="redis_error",
                fail_closed=fail_closed,
            ),
        )
        if fail_closed:
            raise HTTPException(status_code=503, detail="认证服务暂时不可用，请稍后重试") from exc
        return False


async def revoke_refresh_token(user_id: int, token: str, fail_closed: bool = True) -> bool:
    redis_client = get_redis()
    if redis_client is None:
        if fail_closed:
            raise HTTPException(status_code=503, detail="认证服务暂时不可用，请稍后重试")
        return False
    try:
        payload = decode_token(token)
        jti = payload.get("jti")
        if not jti:
            return False
        keys = [_refresh_key(user_id, jti)]
        session_id = payload.get("sid")
        if session_id:
            keys.append(_session_key(user_id, session_id))
        await redis_client.delete(*keys)
        return True
    except RedisError as exc:
        logger.exception("Failed to revoke refresh token user_id=%s", user_id)
        if fail_closed:
            raise HTTPException(status_code=503, detail="认证服务暂时不可用，请稍后重试") from exc
        return False


async def revoke_session_refresh_token(
    user_id: int,
    session_id: str,
    fail_closed: bool = True,
) -> bool:
    redis_client = get_redis()
    if redis_client is None:
        if fail_closed:
            raise HTTPException(status_code=503, detail="认证服务暂时不可用，请稍后重试")
        return False
    try:
        session_key = _session_key(user_id, session_id)
        refresh_key = await redis_client.get(session_key)
        keys = [session_key]
        if refresh_key:
            keys.append(refresh_key)
        await redis_client.delete(*keys)
        return True
    except RedisError as exc:
        logger.exception("Failed to revoke session refresh token user_id=%s session_id=%s", user_id, session_id)
        if fail_closed:
            raise HTTPException(status_code=503, detail="认证服务暂时不可用，请稍后重试") from exc
        return False


async def revoke_other_session_refresh_tokens(
    user_id: int,
    current_session_id: str,
    fail_closed: bool = True,
) -> bool:
    redis_client = get_redis()
    if redis_client is None:
        if fail_closed:
            raise HTTPException(status_code=503, detail="认证服务暂时不可用，请稍后重试")
        return False
    try:
        keys: list[str] = []
        async for session_key in redis_client.scan_iter(match=f"refresh-session:{user_id}:*"):
            if session_key == _session_key(user_id, current_session_id):
                continue
            refresh_key = await redis_client.get(session_key)
            keys.append(session_key)
            if refresh_key:
                keys.append(refresh_key)
        if keys:
            await redis_client.delete(*keys)
        return True
    except RedisError as exc:
        logger.exception("Failed to revoke other session tokens user_id=%s", user_id)
        if fail_closed:
            raise HTTPException(status_code=503, detail="认证服务暂时不可用，请稍后重试") from exc
        return False
