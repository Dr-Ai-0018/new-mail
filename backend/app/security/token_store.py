"""Refresh token 存储与吊销"""

import logging

from fastapi import HTTPException
from redis.exceptions import RedisError

from app.config import settings
from app.logging_utils import format_log_fields
from app.redis import get_redis
from app.security.jwt import decode_token

logger = logging.getLogger(__name__)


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
    try:
        await redis_client.set(
            f"refresh:{user_id}:{jti}",
            token,
            ex=settings.refresh_token_ttl_seconds,
        )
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
        return await redis_client.exists(f"refresh:{user_id}:{jti}") == 1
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
