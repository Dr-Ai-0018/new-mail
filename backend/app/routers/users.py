"""用户账户管理路由"""

import secrets
from datetime import datetime, timezone

from pydantic import ValidationError
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.encoders import jsonable_encoder
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_user, invalidate_cached_password
from app.middleware.rate_limit import rate_limit
from app.models.developer import ApiToken, DeveloperProfile, ManagedMailbox
from app.models.user import CREDENTIAL_SOURCE_EXTERNAL_BIND, User
from app.models.user_session import UserSession
from app.schemas.user import (
    ChangePasswordRequest,
    DeleteAccountRequest,
    UpdateProfileRequest,
    UpdateUserSettingsRequest,
    UserActionResponse,
    UserProfileResponse,
    UserSettings,
    UserSettingsResponse,
)
from app.schemas.user_session import UserSessionDeleteResponse, UserSessionListResponse
from app.security.crypto import encrypt
from app.security.password import hash_password, verify_password
from app.security.token_store import revoke_refresh_tokens, revoke_session_refresh_token
from app.services.audit import safe_log_audit
from app.services.stalwart_admin import stalwart_admin
from app.services.user_sessions import revoke_user_session

router = APIRouter(prefix="/users", tags=["users"])


def _default_settings() -> dict:
    return UserSettings().model_dump(by_alias=True)


def _merge_user_settings(existing: dict | None, updates: dict | None = None) -> dict:
    merged = {**_default_settings(), **(existing or {})}
    if updates:
        merged.update(updates)
    return UserSettings.model_validate(merged).model_dump(by_alias=True)


@router.get("/sessions", response_model=UserSessionListResponse)
async def list_user_sessions(
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("users-sessions-list", 60, 60, scope="user"),
):
    current_session_id = getattr(request.state, "session_id", None)
    sessions = (
        await db.execute(
            select(UserSession)
            .where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
            .order_by(desc(UserSession.last_seen_at), desc(UserSession.created_at))
        )
    ).scalars().all()
    return {
        "sessions": [
            {
                "id": session.id,
                "deviceLabel": session.device_label,
                "ip": session.ip,
                "createdAt": session.created_at,
                "lastSeenAt": session.last_seen_at,
                "isCurrent": session.id == current_session_id,
            }
            for session in sessions
        ]
    }


@router.delete("/sessions/{session_id}", response_model=UserSessionDeleteResponse)
async def delete_user_session(
    session_id: str,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("users-sessions-delete", 20, 300, scope="user", fail_closed=True),
):
    current_session_id = getattr(request.state, "session_id", None)
    if session_id == current_session_id:
        raise HTTPException(status_code=400, detail="不能远程注销当前会话，请直接登出")
    session = (
        await db.execute(
            select(UserSession).where(
                UserSession.id == session_id,
                UserSession.user_id == user.id,
                UserSession.revoked_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")

    await revoke_session_refresh_token(user.id, session_id)
    await revoke_user_session(db, session_id=session_id, user_id=user.id)
    await safe_log_audit(
        db,
        action="user.session_revoke",
        detail={"session_id": session_id},
        user_id=user.id,
        ip=request.client.host if request.client else None,
        commit=True,
    )
    return {"status": "ok"}


@router.get("/settings", response_model=UserSettingsResponse)
async def get_settings(
    user: User = Depends(get_current_user),
    _: None = rate_limit("users-settings-get", 60, 60, scope="user"),
):
    return {"settings": _merge_user_settings(user.settings)}


@router.patch("/settings", response_model=UserSettingsResponse)
async def update_settings(
    req: UpdateUserSettingsRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("users-settings-patch", 60, 60, scope="user"),
):
    updates = req.model_dump(by_alias=True, exclude_unset=True)
    try:
        user.settings = _merge_user_settings(user.settings, updates)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=jsonable_encoder(exc.errors())) from exc
    await db.commit()
    await db.refresh(user)
    return {"settings": user.settings}


@router.post("/settings/reset", response_model=UserSettingsResponse)
async def reset_settings(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("users-settings-reset", 5, 300, scope="user"),
):
    user.settings = _default_settings()
    await db.commit()
    await db.refresh(user)
    return {"settings": user.settings}


@router.patch("/profile", response_model=UserProfileResponse)
async def update_profile(
    req: UpdateProfileRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("users-profile-patch", 60, 60, scope="user"),
):
    old_display_name = user.display_name
    user.display_name = req.display_name
    await db.commit()
    await db.refresh(user)
    if user.credential_source != CREDENTIAL_SOURCE_EXTERNAL_BIND:
        try:
            await stalwart_admin.update_display_name(user.stalwart_username, req.display_name)
        except Exception:
            user.display_name = old_display_name
            await db.commit()
            await db.refresh(user)
            raise
    return {"user": user}


@router.post("/change-password", response_model=UserActionResponse)
async def change_password(
    req: ChangePasswordRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("users-change-password", 3, 60, scope="user", fail_closed=True),
):
    if not verify_password(req.old_password, user.hashed_password):
        raise HTTPException(status_code=400, detail="旧密码错误")
    if req.old_password == req.new_password:
        raise HTTPException(status_code=400, detail="新密码不能与旧密码相同")

    previous_hash = user.hashed_password
    previous_encrypted_password = user.encrypted_app_password
    previous_token_version = user.token_version
    is_external_bind = user.credential_source == CREDENTIAL_SOURCE_EXTERNAL_BIND
    new_app_password = None if is_external_bind else secrets.token_urlsafe(32)
    user.hashed_password = hash_password(req.new_password)
    if new_app_password is not None:
        user.encrypted_app_password = encrypt(new_app_password)
    user.token_version += 1
    await db.commit()
    await db.refresh(user)
    if new_app_password is not None:
        try:
            await stalwart_admin.set_app_password(user.stalwart_username, new_app_password)
        except Exception:
            user.hashed_password = previous_hash
            user.encrypted_app_password = previous_encrypted_password
            user.token_version = previous_token_version
            await db.commit()
            await db.refresh(user)
            raise
    invalidate_cached_password(user.id)
    await revoke_refresh_tokens(user.id, fail_closed=False)
    await safe_log_audit(
        db,
        action="user.change_password",
        detail={},
        user_id=user.id,
        ip=request.client.host if request.client else None,
        commit=True,
    )
    return {"status": "ok"}


@router.delete("/account", response_model=UserActionResponse)
async def delete_account(
    req: DeleteAccountRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("users-account-delete", 60, 60, scope="user"),
):
    if not verify_password(req.password, user.hashed_password):
        raise HTTPException(status_code=400, detail="密码错误")

    profile = (
        await db.execute(
            select(DeveloperProfile)
            .where(DeveloperProfile.user_id == user.id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    active_api_tokens = (
        await db.execute(
            select(ApiToken)
            .where(ApiToken.user_id == user.id, ApiToken.revoked_at.is_(None))
            .with_for_update()
        )
    ).scalars().all()
    active_managed_mailboxes = (
        await db.execute(
            select(ManagedMailbox)
            .where(
                ManagedMailbox.owner_user_id == user.id,
                ManagedMailbox.status != "suspended",
            )
            .with_for_update()
        )
    ).scalars().all()

    previous_is_active = user.is_active
    previous_token_version = user.token_version
    previous_profile_status = profile.status if profile is not None else None
    previous_token_revocations = [(token, token.revoked_at) for token in active_api_tokens]
    previous_mailbox_statuses = [(mailbox, mailbox.status) for mailbox in active_managed_mailboxes]
    revoked_at = datetime.now(timezone.utc)
    user.is_active = False
    user.token_version += 1
    if profile is not None:
        profile.status = "suspended"
    for token in active_api_tokens:
        token.revoked_at = revoked_at
    for mailbox in active_managed_mailboxes:
        mailbox.status = "suspended"
    await db.commit()
    await db.refresh(user)
    if user.credential_source != CREDENTIAL_SOURCE_EXTERNAL_BIND:
        try:
            await stalwart_admin.delete_account(user.stalwart_username)
        except Exception:
            user.is_active = previous_is_active
            user.token_version = previous_token_version
            if profile is not None and previous_profile_status is not None:
                profile.status = previous_profile_status
            for token, previous_revoked_at in previous_token_revocations:
                token.revoked_at = previous_revoked_at
            for mailbox, previous_status in previous_mailbox_statuses:
                mailbox.status = previous_status
            await db.commit()
            await db.refresh(user)
            raise
    invalidate_cached_password(user.id)
    await revoke_refresh_tokens(user.id, fail_closed=False)
    developer_cleanup = {
        "profile_id": profile.id if profile is not None else None,
        "profile_status": profile.status if profile is not None else None,
        "revoked_api_tokens": len(active_api_tokens),
        "suspended_managed_mailboxes": len(active_managed_mailboxes),
    }
    if profile is not None or active_api_tokens or active_managed_mailboxes:
        await safe_log_audit(
            db,
            action="user.developer_cleanup",
            detail=developer_cleanup,
            user_id=user.id,
            ip=request.client.host if request.client else None,
            commit=True,
        )
    await safe_log_audit(
        db,
        action="user.delete_account",
        detail=developer_cleanup,
        user_id=user.id,
        ip=request.client.host if request.client else None,
        commit=True,
    )
    return {"status": "ok"}
