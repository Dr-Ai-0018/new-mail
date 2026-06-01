"""FastAPI 依赖注入"""

import logging
import time

from fastapi import Depends, HTTPException, status
from fastapi import Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.http import get_http_client
from app.models.user import User
from app.security.crypto import decrypt
from app.security.jwt import decode_token
from app.services.jmap_client import JMAPClient

security = HTTPBearer()
logger = logging.getLogger(__name__)
PWD_CACHE_TTL = 600
_pwd_cache: dict[int, tuple[bytes, str, float]] = {}


def _get_cached_password(user_id: int, encrypted_password: bytes) -> str:
    now = time.monotonic()
    cached = _pwd_cache.get(user_id)
    if cached is not None:
        cached_encrypted, password, expires_at = cached
        if cached_encrypted == encrypted_password and now < expires_at:
            return password

    password = decrypt(encrypted_password)
    _pwd_cache[user_id] = (encrypted_password, password, now + PWD_CACHE_TTL)
    return password


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db),
) -> User:
    """从 JWT 中解析当前用户"""
    request_start = time.perf_counter()
    request.state.auth_started_at = request_start
    try:
        decode_start = time.perf_counter()
        payload = decode_token(credentials.credentials)
        if payload.get("type") != "access":
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token type")
        user_id = int(payload["sub"])
        token_version = int(payload.get("ver", 0))
        decode_ms = (time.perf_counter() - decode_start) * 1000
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

    db_start = time.perf_counter()
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    db_ms = (time.perf_counter() - db_start) * 1000
    total_ms = (time.perf_counter() - request_start) * 1000
    logger.info(
        "auth.current_user timing user_id=%s decode_ms=%.2f db_ms=%.2f total_ms=%.2f path=%s",
        user_id,
        decode_ms,
        db_ms,
        total_ms,
        request.url.path,
    )
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found or inactive")
    if user.token_version != token_version:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token revoked")
    return user


async def get_jmap_client(user: User = Depends(get_current_user)) -> JMAPClient:
    """为当前用户创建 JMAP 客户端"""
    try:
        app_password = _get_cached_password(user.id, user.encrypted_app_password)
    except Exception:
        raise HTTPException(status_code=500, detail="邮箱凭据异常，请联系管理员")
    return JMAPClient(
        username=user.stalwart_username,
        app_password=app_password,
        http_client=get_http_client(),
    )


async def require_admin(user: User = Depends(get_current_user)) -> User:
    """要求管理员权限"""
    if not user.is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin required")
    return user


async def get_admin_user(user: User = Depends(get_current_user)) -> User:
    """管理员依赖注入"""
    return await require_admin(user)
