"""注册 / 登录 / 刷新 token"""

import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_user
from app.exceptions import StalwartError
from app.models.user import User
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


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(req: RegisterRequest, db: AsyncSession = Depends(get_db)):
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

    return TokenResponse(
        access_token=create_access_token(user.id, user.username),
        refresh_token=create_refresh_token(user.id),
    )


@router.post("/login", response_model=TokenResponse)
async def login(req: LoginRequest, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.username == req.username))
    user = result.scalar_one_or_none()

    if not user or not verify_password(req.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Invalid credentials")

    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account disabled")

    return TokenResponse(
        access_token=create_access_token(user.id, user.username),
        refresh_token=create_refresh_token(user.id),
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh(req: RefreshRequest, db: AsyncSession = Depends(get_db)):
    try:
        payload = decode_token(req.refresh_token)
        if payload.get("type") != "refresh":
            raise HTTPException(status_code=401, detail="Invalid token type")
        user_id = int(payload["sub"])
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid refresh token")

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="User not found")

    return TokenResponse(
        access_token=create_access_token(user.id, user.username),
        refresh_token=create_refresh_token(user.id),
    )


@router.get("/me", response_model=UserResponse)
async def me(user: User = Depends(get_current_user)):
    return user
