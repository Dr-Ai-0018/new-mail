"""注册 / 登录 / 刷新 token"""

import logging
import time

from fastapi import APIRouter, Depends, HTTPException, Request, status
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.deps import get_current_user
from app.exceptions import StalwartError
from app.middleware.rate_limit import rate_limit
from app.models.user import User
from app.redis import get_redis
from app.schemas.auth import (
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)
from app.security.crypto import encrypt
from app.security.jwt import create_access_token, create_refresh_token, decode_token
from app.security.password import hash_password, verify_password
from app.services.stalwart_admin import stalwart_admin

router = APIRouter(prefix="/auth", tags=["auth"])
logger = logging.getLogger(__name__)


def _require_redis_client():
    redis_client = get_redis()
    if redis_client is None:
        raise HTTPException(status_code=503, detail="认证服务暂时不可用，请稍后重试")
    return redis_client


async def store_refresh_token(user_id: int, token: str) -> None:
    redis_client = _require_redis_client()

    payload = decode_token(token)
    jti = payload.get("jti")
    if not jti:
        return
    try:
        await redis_client.setex(
            f"refresh:{user_id}:{jti}",
            settings.refresh_token_ttl_seconds,
            token,
        )
    except RedisError as exc:
        logger.exception("Failed to store refresh token for user %s", user_id)
        raise HTTPException(status_code=503, detail="认证服务暂时不可用，请稍后重试") from exc


async def refresh_token_exists(user_id: int, token: str) -> bool:
    redis_client = get_redis()
    if redis_client is None:
        logger.warning("Redis unavailable while validating refresh token for user %s", user_id)
        return False

    payload = decode_token(token)
    jti = payload.get("jti")
    if not jti:
        return False
    try:
        return await redis_client.exists(f"refresh:{user_id}:{jti}") == 1
    except RedisError:
        logger.exception("Failed to validate refresh token for user %s", user_id)
        return False


async def revoke_refresh_tokens(user_id: int) -> None:
    redis_client = _require_redis_client()

    keys: list[str] = []
    try:
        async for key in redis_client.scan_iter(match=f"refresh:{user_id}:*"):
            keys.append(key)
        if keys:
            await redis_client.delete(*keys)
    except RedisError as exc:
        logger.exception("Failed to revoke refresh tokens for user %s", user_id)
        raise HTTPException(status_code=503, detail="认证服务暂时不可用，请稍后重试") from exc


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(
    req: RegisterRequest,
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("auth-register", 3, 60, fail_closed=True),
):
    # 检查用户名是否已存在
    existing = await db.execute(select(User).where(User.username == req.username))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Username already taken")

    email = f"{req.username}@example.com"

    # 在 Stalwart 创建邮箱账户
    try:
        app_password = await stalwart_admin.create_account(
            username=req.username,
            display_name=req.display_name,
        )
    except StalwartError:
        logger.exception("Stalwart mailbox creation failed for user %s", req.username)
        raise HTTPException(status_code=502, detail="邮箱创建失败，请稍后重试")
    except Exception:
        logger.exception("Unexpected mailbox creation failure for user %s", req.username)
        raise HTTPException(status_code=500, detail="注册失败，请稍后重试")

    # 创建本地用户
    user = User(
        username=req.username,
        email=email,
        display_name=req.display_name,
        hashed_password=hash_password(req.password),
        stalwart_username=req.username,
        encrypted_app_password=encrypt(app_password),
    )
    try:
        db.add(user)
        await db.commit()
        await db.refresh(user)
    except Exception:
        await db.rollback()
        logger.exception("Database create user failed, cleaning stalwart account for %s", req.username)
        try:
            await stalwart_admin.delete_account(req.username)
        except Exception:
            logger.exception("Failed to cleanup stalwart account for %s", req.username)
        raise HTTPException(status_code=500, detail="注册失败，请稍后重试")

    access_token = create_access_token(user.id, user.username)
    refresh_token = create_refresh_token(user.id)
    await store_refresh_token(user.id, refresh_token)

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
    )


@router.post("/login", response_model=TokenResponse)
async def login(
    req: LoginRequest,
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("auth-login", 5, 60, fail_closed=True),
):
    result = await db.execute(select(User).where(User.username == req.username))
    user = result.scalar_one_or_none()

    if not user or not verify_password(req.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Invalid credentials")

    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account disabled")

    access_token = create_access_token(user.id, user.username)
    refresh_token = create_refresh_token(user.id)
    await store_refresh_token(user.id, refresh_token)

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    req: RefreshRequest,
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("auth-refresh", 10, 60, fail_closed=True),
):
    try:
        payload = decode_token(req.refresh_token)
        if payload.get("type") != "refresh":
            raise HTTPException(status_code=401, detail="Invalid token type")
        user_id = int(payload["sub"])
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid refresh token")

    if not await refresh_token_exists(user_id, req.refresh_token):
        raise HTTPException(status_code=401, detail="Refresh token revoked")

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="User not found")

    await revoke_refresh_tokens(user.id)
    access_token = create_access_token(user.id, user.username)
    refresh_token = create_refresh_token(user.id)
    await store_refresh_token(user.id, refresh_token)

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
    )


@router.get("/me", response_model=UserResponse)
async def me(request: Request, user: User = Depends(get_current_user)):
    request_started_at = getattr(request.state, "auth_started_at", None)
    if request_started_at is not None:
        logger.info(
            "auth.me timing user_id=%s total_ms=%.2f",
            user.id,
            (time.perf_counter() - request_started_at) * 1000,
        )
    return user


@router.post("/logout", status_code=status.HTTP_200_OK)
async def logout(user: User = Depends(get_current_user)):
    await revoke_refresh_tokens(user.id)
    return {"status": "ok"}
