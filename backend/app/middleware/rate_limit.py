"""请求频率限制"""

from fastapi import Depends, HTTPException, Request

from app.deps import get_current_user
from app.models.user import User
from app.redis import get_redis


def rate_limit(
    key_prefix: str,
    max_requests: int,
    window_seconds: int,
    scope: str = "ip",
) -> Depends:
    async def enforce(key_suffix: str) -> None:
        redis_client = get_redis()
        if redis_client is None:
            return

        key = f"rl:{key_prefix}:{key_suffix}"
        count = await redis_client.incr(key)
        if count == 1:
            await redis_client.expire(key, window_seconds)
        if count > max_requests:
            raise HTTPException(status_code=429, detail="请求过于频繁，请稍后重试")

    if scope == "user":
        async def check_user(user: User = Depends(get_current_user)):
            await enforce(str(user.id))

        return Depends(check_user)

    async def check_ip(request: Request):
        key_suffix = request.client.host if request.client else "unknown"
        await enforce(key_suffix)

    return Depends(check_ip)
