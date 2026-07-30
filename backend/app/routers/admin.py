"""管理员系统路由"""

from __future__ import annotations

import secrets
from datetime import datetime, time, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import asc, desc, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_admin_user, invalidate_cached_password
from app.middleware.rate_limit import rate_limit
from app.models.audit_log import AuditLog
from app.models.developer import ApiToken, DeveloperProfile, ManagedMailbox
from app.models.system_config import SystemConfig
from app.models.user import CREDENTIAL_SOURCE_EXTERNAL_BIND, User
from app.schemas.admin import (
    AdminPasswordResetResponse,
    AdminUserDetailResponse,
    AdminUserListResponse,
    AdminUserUpdate,
    AuditLogListResponse,
    DashboardResponse,
    SystemConfigEntry,
    SystemConfigResponse,
    SystemConfigUpdateRequest,
)
from app.security.crypto import decrypt
from app.security.crypto import encrypt
from app.security.password import hash_password
from app.security.token_store import revoke_refresh_tokens
from app.services.audit import safe_log_audit
from app.services.stalwart_admin import stalwart_admin
from app.services.system_config import (
    clear_system_config_cache,
    get_default_system_config,
    get_system_config_rows,
    set_rate_limit_multiplier_cache,
)

router = APIRouter(prefix="/admin", tags=["admin"])

USER_SORT_FIELDS = {
    "username": User.username,
    "email": User.email,
    "display_name": User.display_name,
    "created_at": User.created_at,
    "updated_at": User.updated_at,
    "is_active": User.is_active,
    "is_admin": User.is_admin,
}


async def _suspend_developer_resources(db: AsyncSession, user_id: int) -> dict[str, int | str | None]:
    """Suspend developer state when an administrator disables the owning user."""
    profile = (
        await db.execute(
            select(DeveloperProfile)
            .where(DeveloperProfile.user_id == user_id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if profile is not None:
        profile.status = "suspended"

    revoked_at = datetime.now(timezone.utc)
    token_result = await db.execute(
        update(ApiToken)
        .where(ApiToken.user_id == user_id, ApiToken.revoked_at.is_(None))
        .values(revoked_at=revoked_at)
    )
    mailbox_result = await db.execute(
        update(ManagedMailbox)
        .where(
            ManagedMailbox.owner_user_id == user_id,
            ManagedMailbox.status != "suspended",
        )
        .values(status="suspended")
    )
    return {
        "profile_id": profile.id if profile is not None else None,
        "profile_status": profile.status if profile is not None else None,
        "revoked_api_tokens": token_result.rowcount or 0,
        "suspended_managed_mailboxes": mailbox_result.rowcount or 0,
    }


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _temporary_password() -> str:
    return f"Temp{secrets.token_urlsafe(9)}1"


async def _build_config_response(db: AsyncSession) -> SystemConfigResponse:
    rows = await get_system_config_rows(db)
    payload: dict[str, SystemConfigEntry] = {}
    for key, default_value in get_default_system_config().items():
        row = rows.get(key)
        payload[key] = SystemConfigEntry(
            key=key,
            value=row.value if row else default_value,
            updatedAt=row.updated_at if row else None,
            updatedBy=row.updated_by if row else None,
        )
    return SystemConfigResponse(config=payload)


async def _mark_developer_flags(db: AsyncSession, users: list[User]) -> None:
    if not users:
        return
    developer_ids = set(
        (
            await db.execute(
                select(DeveloperProfile.user_id).where(
                    DeveloperProfile.user_id.in_([user.id for user in users])
                )
            )
        ).scalars().all()
    )
    for user in users:
        user.is_developer = user.id in developer_ids


@router.get("/users", response_model=AdminUserListResponse)
async def list_users(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    q: str | None = Query(default=None, min_length=1),
    sort_by: str = Query(default="created_at"),
    sort_order: str = Query(default="desc", pattern="^(asc|desc)$"),
    admin: User = Depends(get_admin_user),
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("admin-users-list", 60, 60, scope="user"),
):
    sort_column = USER_SORT_FIELDS.get(sort_by, User.created_at)
    order_clause = asc(sort_column) if sort_order == "asc" else desc(sort_column)

    filters = []
    if q:
        like = f"%{q}%"
        filters.append(or_(
            User.username.ilike(like),
            User.email.ilike(like),
            User.display_name.ilike(like),
        ))

    total_stmt = select(func.count()).select_from(User)
    list_stmt = select(User)
    if filters:
        total_stmt = total_stmt.where(*filters)
        list_stmt = list_stmt.where(*filters)

    total = (await db.execute(total_stmt)).scalar_one()
    users = (await db.execute(list_stmt.order_by(order_clause).offset(offset).limit(limit))).scalars().all()
    await _mark_developer_flags(db, list(users))
    return {"users": users, "total": total, "limit": limit, "offset": offset}


@router.get("/users/{user_id}", response_model=AdminUserDetailResponse)
async def get_user_detail(
    user_id: int,
    admin: User = Depends(get_admin_user),
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("admin-users-detail", 60, 60, scope="user"),
):
    user = await db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    await _mark_developer_flags(db, [user])
    return {"user": user}


@router.patch("/users/{user_id}", response_model=AdminUserDetailResponse)
async def update_user(
    user_id: int,
    req: AdminUserUpdate,
    request: Request,
    admin: User = Depends(get_admin_user),
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("admin-users-update", 60, 60, scope="user"),
):
    user = await db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    updates = req.model_dump(exclude_none=True, by_alias=False)
    if user.id == admin.id:
        if updates.get("is_active") is False:
            raise HTTPException(status_code=400, detail="管理员不能禁用自己")
        if updates.get("is_admin") is False:
            raise HTTPException(status_code=400, detail="管理员不能降级自己")

    old_display_name = user.display_name
    if "display_name" in updates:
        user.display_name = updates["display_name"]
    developer_cleanup = None
    if "is_active" in updates:
        user.is_active = updates["is_active"]
        if updates["is_active"] is False:
            user.token_version += 1
            developer_cleanup = await _suspend_developer_resources(db, user.id)
            invalidate_cached_password(user.id)
            await revoke_refresh_tokens(user.id, fail_closed=False)
    if "is_admin" in updates:
        user.is_admin = updates["is_admin"]

    await db.commit()
    await db.refresh(user)
    if "display_name" in updates and user.credential_source != CREDENTIAL_SOURCE_EXTERNAL_BIND:
        try:
            await stalwart_admin.update_display_name(user.stalwart_username, updates["display_name"])
        except Exception:
            user.display_name = old_display_name
            await db.commit()
            await db.refresh(user)
            raise
    await safe_log_audit(
        db,
        action="admin.user_update",
        detail={
            "target_user_id": user.id,
            "updates": req.model_dump(exclude_none=True, by_alias=True),
            "developer_cleanup": developer_cleanup,
        },
        user_id=admin.id,
        ip=_client_ip(request),
        commit=True,
    )
    await _mark_developer_flags(db, [user])
    return {"user": user}


@router.delete("/users/{user_id}", response_model=AdminUserDetailResponse)
async def disable_user(
    user_id: int,
    request: Request,
    admin: User = Depends(get_admin_user),
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("admin-users-delete", 60, 60, scope="user"),
):
    if user_id == admin.id:
        raise HTTPException(status_code=400, detail="管理员不能禁用自己")
    user = await db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    user.is_active = False
    user.token_version += 1
    developer_cleanup = await _suspend_developer_resources(db, user.id)
    await db.commit()
    await db.refresh(user)
    invalidate_cached_password(user.id)
    await revoke_refresh_tokens(user.id, fail_closed=False)
    await safe_log_audit(
        db,
        action="admin.user_disable",
        detail={"target_user_id": user.id, "developer_cleanup": developer_cleanup},
        user_id=admin.id,
        ip=_client_ip(request),
        commit=True,
    )
    await _mark_developer_flags(db, [user])
    return {"user": user}


@router.post("/users/{user_id}/reset-password", response_model=AdminPasswordResetResponse)
async def reset_user_password(
    user_id: int,
    request: Request,
    admin: User = Depends(get_admin_user),
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("admin-users-reset-password", 60, 60, scope="user"),
):
    user = await db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    previous_hash = user.hashed_password
    previous_encrypted_password = user.encrypted_app_password
    previous_token_version = user.token_version
    is_external_bind = user.credential_source == CREDENTIAL_SOURCE_EXTERNAL_BIND
    temp_password = _temporary_password()
    new_app_password = None if is_external_bind else secrets.token_urlsafe(32)
    user.hashed_password = hash_password(temp_password)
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
            await stalwart_admin.set_app_password(
                user.stalwart_username,
                decrypt(previous_encrypted_password),
            )
            raise
    invalidate_cached_password(user.id)
    await revoke_refresh_tokens(user.id, fail_closed=False)
    await safe_log_audit(
        db,
        action="admin.user_reset_password",
        detail={"target_user_id": user.id},
        user_id=admin.id,
        ip=_client_ip(request),
        commit=True,
    )
    return {"status": "ok", "temporaryPassword": temp_password}


@router.get("/config", response_model=SystemConfigResponse)
async def get_admin_config(
    admin: User = Depends(get_admin_user),
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("admin-config-get", 60, 60, scope="user"),
):
    return await _build_config_response(db)


@router.patch("/config", response_model=SystemConfigResponse)
async def patch_admin_config(
    req: SystemConfigUpdateRequest,
    request: Request,
    admin: User = Depends(get_admin_user),
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("admin-config-patch", 60, 60, scope="user"),
):
    updates = req.model_dump(exclude_none=True, by_alias=False)
    rows = await get_system_config_rows(db)
    for key, value in updates.items():
        row = rows.get(key)
        if row is None:
            row = SystemConfig(key=key, value=value, updated_by=admin.id)
            db.add(row)
            rows[key] = row
        else:
            row.value = value
            row.updated_by = admin.id
    await db.commit()
    if "rate_limit_multiplier" in updates:
        await set_rate_limit_multiplier_cache(updates["rate_limit_multiplier"])
    else:
        clear_system_config_cache()
    await safe_log_audit(
        db,
        action="admin.config_update",
        detail={"updates": req.model_dump(exclude_none=True, by_alias=True)},
        user_id=admin.id,
        ip=_client_ip(request),
        commit=True,
    )
    return await _build_config_response(db)


@router.get("/dashboard", response_model=DashboardResponse)
async def get_dashboard(
    admin: User = Depends(get_admin_user),
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("admin-dashboard", 60, 60, scope="user"),
):
    total_users = (await db.execute(select(func.count()).select_from(User))).scalar_one()
    active_users = (await db.execute(select(func.count()).select_from(User).where(User.is_active.is_(True)))).scalar_one()
    today_start = datetime.combine(datetime.now(timezone.utc).date(), time.min, tzinfo=timezone.utc)
    today_registered = (await db.execute(
        select(func.count()).select_from(User).where(User.created_at >= today_start)
    )).scalar_one()
    total_emails_sent = (await db.execute(
        select(func.count()).select_from(AuditLog).where(AuditLog.action == "email.send")
    )).scalar_one()
    return {
        "totalUsers": total_users,
        "activeUsers": active_users,
        "todayRegistered": today_registered,
        "totalEmailsSent": total_emails_sent,
        "dbSizeMb": None,
    }


@router.get("/audit-logs", response_model=AuditLogListResponse)
async def list_audit_logs(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    action: str | None = Query(default=None),
    user_id: int | None = Query(default=None, alias="userId"),
    from_time: datetime | None = Query(default=None, alias="from"),
    to_time: datetime | None = Query(default=None, alias="to"),
    admin: User = Depends(get_admin_user),
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("admin-audit-logs", 60, 60, scope="user"),
):
    filters = []
    if action:
        filters.append(AuditLog.action == action)
    if user_id is not None:
        filters.append(AuditLog.user_id == user_id)
    if from_time is not None:
        filters.append(AuditLog.created_at >= from_time)
    if to_time is not None:
        filters.append(AuditLog.created_at <= to_time)

    total_stmt = select(func.count()).select_from(AuditLog)
    list_stmt = select(AuditLog)
    if filters:
        total_stmt = total_stmt.where(*filters)
        list_stmt = list_stmt.where(*filters)

    total = (await db.execute(total_stmt)).scalar_one()
    logs = (await db.execute(
        list_stmt.order_by(desc(AuditLog.created_at)).offset(offset).limit(limit)
    )).scalars().all()
    return {"logs": logs, "total": total, "limit": limit, "offset": offset}
