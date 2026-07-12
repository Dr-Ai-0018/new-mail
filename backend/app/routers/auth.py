"""注册 / 登录 / 刷新 token"""

import logging
import time
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.deps import get_current_user
from app.exceptions import StalwartError
from app.middleware.rate_limit import rate_limit
from app.models.user import User
from app.logging_utils import format_log_fields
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
from app.security.token_store import (
    refresh_token_exists,
    revoke_refresh_token,
    revoke_refresh_tokens,
    revoke_session_refresh_token,
    store_refresh_token,
)
from app.services.audit import safe_log_audit
from app.services.system_config import get_system_config_map
from app.services.stalwart_admin import stalwart_admin
from app.services.user_sessions import create_user_session, revoke_user_session, rotate_user_session

router = APIRouter(prefix="/auth", tags=["auth"])
logger = logging.getLogger(__name__)


def _client_ip(request: Request | None) -> str | None:
    return request.client.host if request and request.client else None


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(
    req: RegisterRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("auth-register", 3, 60, fail_closed=True),
):
    system_config = await get_system_config_map(db)
    if not bool(system_config.get("registration_enabled", True)):
        raise HTTPException(status_code=403, detail="注册已关闭")

    # 检查用户名是否已存在
    existing = await db.execute(select(User).where(User.username == req.username))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Username already taken")

    email = f"{req.username}@{settings.mail_domain}"
    first_user_count = await db.execute(select(func.count()).select_from(User))
    is_first_user = first_user_count.scalar_one() == 0
    is_configured_admin = bool(settings.admin_username) and req.username == settings.admin_username
    is_bootstrap_admin = is_first_user or is_configured_admin

    # 在 Stalwart 创建邮箱账户
    try:
        app_password = await stalwart_admin.create_account(
            username=req.username,
            display_name=req.display_name,
        )
    except StalwartError:
        logger.exception(
            "auth_register %s",
            format_log_fields(
                username=req.username,
                failure_stage="stalwart_create_account",
                failure_type="stalwart_error",
                ip=_client_ip(request),
            ),
        )
        raise HTTPException(status_code=502, detail="邮箱创建失败，请稍后重试")
    except Exception:
        logger.exception(
            "auth_register %s",
            format_log_fields(
                username=req.username,
                failure_stage="stalwart_create_account",
                failure_type="unexpected_error",
                ip=_client_ip(request),
            ),
        )
        raise HTTPException(status_code=500, detail="注册失败，请稍后重试")

    # 创建本地用户
    user = User(
        username=req.username,
        email=email,
        display_name=req.display_name,
        hashed_password=hash_password(req.password),
        stalwart_username=req.username,
        encrypted_app_password=encrypt(app_password),
        is_admin=is_bootstrap_admin,
    )
    try:
        db.add(user)
        await db.commit()
        await db.refresh(user)
        await safe_log_audit(
            db,
            action="auth.register",
            detail={"username": user.username, "is_admin": user.is_admin},
            user_id=user.id,
            ip=_client_ip(request),
            commit=True,
        )
    except Exception:
        await db.rollback()
        logger.exception(
            "auth_register %s",
            format_log_fields(
                username=req.username,
                failure_stage="local_user_create",
                cleanup="stalwart_delete_account",
                ip=_client_ip(request),
            ),
        )
        try:
            await stalwart_admin.delete_account(req.username)
        except Exception:
            logger.exception(
                "auth_register %s",
                format_log_fields(
                    username=req.username,
                    failure_stage="cleanup_stalwart_account",
                    ip=_client_ip(request),
                ),
            )
        raise HTTPException(status_code=500, detail="注册失败，请稍后重试")

    session_id = uuid4().hex
    access_token = create_access_token(user.id, user.username, user.token_version, session_id)
    refresh_token = create_refresh_token(user.id, user.token_version, session_id)
    try:
        await store_refresh_token(user.id, refresh_token)
        await create_user_session(
            db,
            session_id=session_id,
            user_id=user.id,
            refresh_token=refresh_token,
            request=request,
        )
    except Exception:
        await revoke_refresh_token(user.id, refresh_token, fail_closed=False)
        await db.rollback()
        try:
            await db.delete(user)
            await db.commit()
        except Exception:
            await db.rollback()
            logger.exception(
                "auth_register %s",
                format_log_fields(
                    username=req.username,
                    failure_stage="rollback_local_user_after_token_store_failure",
                    ip=_client_ip(request),
                ),
            )
        try:
            await stalwart_admin.delete_account(req.username)
        except Exception:
            logger.exception(
                "auth_register %s",
                format_log_fields(
                    username=req.username,
                    failure_stage="cleanup_stalwart_after_token_store_failure",
                    ip=_client_ip(request),
                ),
            )
        raise

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
    )


@router.post("/login", response_model=TokenResponse)
async def login(
    req: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("auth-login", 5, 60, fail_closed=True),
):
    result = await db.execute(select(User).where(User.username == req.username))
    user = result.scalar_one_or_none()

    if not user or not verify_password(req.password, user.hashed_password):
        await safe_log_audit(
            db,
            action="auth.login_failed",
            detail={"username": req.username},
            user_id=user.id if user else None,
            ip=_client_ip(request),
            commit=True,
        )
        raise HTTPException(status_code=401, detail="Invalid credentials")

    if not user.is_active:
        await safe_log_audit(
            db,
            action="auth.login_disabled",
            detail={"username": req.username},
            user_id=user.id,
            ip=_client_ip(request),
            commit=True,
        )
        raise HTTPException(status_code=403, detail="Account disabled")

    # 如果 .env 配置了 ADMIN_USERNAME 且匹配，自动提升为管理员
    if (
        settings.admin_username
        and user.username == settings.admin_username
        and not user.is_admin
    ):
        # ADMIN_USERNAME 是管理员自举兜底，避免早期数据漏标导致超管被锁在后台外。
        user.is_admin = True
        await db.commit()
        await db.refresh(user)
        logger.info(
            "auth_login %s",
            format_log_fields(
                username=user.username,
                event="auto_promote_admin",
                reason="admin_username_match",
            ),
        )

    session_id = uuid4().hex
    access_token = create_access_token(user.id, user.username, user.token_version, session_id)
    refresh_token = create_refresh_token(user.id, user.token_version, session_id)
    try:
        await store_refresh_token(user.id, refresh_token)
        await create_user_session(
            db,
            session_id=session_id,
            user_id=user.id,
            refresh_token=refresh_token,
            request=request,
        )
    except Exception:
        await revoke_refresh_token(user.id, refresh_token, fail_closed=False)
        raise
    await safe_log_audit(
        db,
        action="auth.login_success",
        detail={"username": user.username},
        user_id=user.id,
        ip=_client_ip(request),
        commit=True,
    )

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    req: RefreshRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("auth-refresh", 10, 60, fail_closed=True),
):
    try:
        payload = decode_token(req.refresh_token)
        if payload.get("type") != "refresh":
            raise HTTPException(status_code=401, detail="Invalid token type")
        user_id = int(payload["sub"])
        token_version = int(payload.get("ver", 0))
        session_id = payload.get("sid")
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid refresh token")

    if not await refresh_token_exists(user_id, req.refresh_token):
        raise HTTPException(status_code=401, detail="Refresh token revoked")

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="User not found")
    if user.token_version != token_version:
        raise HTTPException(status_code=401, detail="Refresh token revoked")

    new_session_id = session_id or uuid4().hex
    access_token = create_access_token(user.id, user.username, user.token_version, new_session_id)
    refresh_token = create_refresh_token(user.id, user.token_version, new_session_id)
    await revoke_refresh_token(user.id, req.refresh_token)
    try:
        await store_refresh_token(user.id, refresh_token)
        if session_id:
            rotated = await rotate_user_session(
                db,
                session_id=session_id,
                user_id=user.id,
                old_refresh_token=req.refresh_token,
                new_refresh_token=refresh_token,
            )
            if rotated is None:
                raise HTTPException(status_code=401, detail="Refresh session revoked")
        else:
            await create_user_session(
                db,
                session_id=new_session_id,
                user_id=user.id,
                refresh_token=refresh_token,
                request=request,
            )
    except Exception:
        await revoke_refresh_token(user.id, refresh_token, fail_closed=False)
        raise

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
    )


@router.get("/me", response_model=UserResponse)
async def me(request: Request, user: User = Depends(get_current_user)):
    request_started_at = getattr(request.state, "auth_started_at", None)
    if request_started_at is not None:
        logger.info(
            "auth_me %s",
            format_log_fields(
                user_id=user.id,
                total_ms=f"{(time.perf_counter() - request_started_at) * 1000:.2f}",
            ),
        )
    return user


@router.post("/logout", status_code=status.HTTP_200_OK)
async def logout(
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    session_id = getattr(request.state, "session_id", None)
    if session_id:
        await revoke_session_refresh_token(user.id, session_id)
        await revoke_user_session(db, session_id=session_id, user_id=user.id)
    else:
        await revoke_refresh_tokens(user.id)
    return {"status": "ok"}
