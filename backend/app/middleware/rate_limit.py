"""请求频率限制"""

import logging

from fastapi import Depends, HTTPException, Request
from redis.exceptions import RedisError

from app.deps import get_current_user
from app.models.user import User
from app.redis import get_redis

logger = logging.getLogger(__name__)


def rate_limit(
    key_prefix: str,
    max_requests: int,
    window_seconds: int,
    scope: str = "ip",
    fail_closed: bool = False,
) -> Depends:
    async def enforce(key_suffix: str) -> None:
        redis_client = get_redis()
        if redis_client is None:
            if fail_closed:
                raise HTTPException(status_code=503, detail="服务暂时不可用，请稍后重试")
            return

        key = f"rl:{key_prefix}:{key_suffix}"
        try:
            count = await redis_client.incr(key)
            if count == 1:
                await redis_client.expire(key, window_seconds)
            if count > max_requests:
                raise HTTPException(status_code=429, detail="请求过于频繁，请稍后重试")
        except RedisError as exc:
            logger.exception("Rate limit failed for %s", key)
            if fail_closed:
                raise HTTPException(status_code=503, detail="服务暂时不可用，请稍后重试") from exc

    if scope == "user":
        async def check_user(user: User = Depends(get_current_user)):
            await enforce(str(user.id))

        return Depends(check_user)

    async def check_ip(request: Request):
        key_suffix = request.client.host if request.client else "unknown"
        await enforce(key_suffix)

    return Depends(check_ip)
