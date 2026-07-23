"""Administrator governance endpoints for developers and managed mailboxes."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_admin_user
from app.middleware.rate_limit import rate_limit
from app.models.developer import ApiToken, DeveloperProfile, ManagedMailbox
from app.models.user import User
from app.redis import get_redis
from app.schemas.admin import AdminHealthResponse
from app.schemas.developer import (
    AdminDeveloperListResponse,
    AdminDeveloperResponse,
    AdminDeveloperUpdate,
    AdminManagedMailboxListResponse,
    AdminManagedMailboxResponse,
    AdminManagedMailboxUpdate,
    AdminStatsOverviewResponse,
    AdminTokenRevokeResponse,
    ManagedMailboxDeleteResponse,
)
from app.services.audit import safe_log_audit
from app.services.dev_metrics import get_dev_logs, get_dev_overview
from app.services.delayed_send import get_outbox_metrics
from app.services.managed_mailbox import (
    ManagedMailboxOperationError,
    delete_managed_mailbox,
    mailbox_info,
)
from app.services.stalwart_admin import stalwart_admin

router = APIRouter(prefix="/admin", tags=["admin-developer-governance"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


async def _usage_maps(db: AsyncSession) -> tuple[dict[int, int], dict[int, int]]:
    mailbox_rows = (
        await db.execute(
            select(ManagedMailbox.owner_user_id, func.count(ManagedMailbox.id)).group_by(
                ManagedMailbox.owner_user_id
            )
        )
    ).all()
    token_rows = (
        await db.execute(
            select(ApiToken.user_id, func.count(ApiToken.id))
            .where(ApiToken.revoked_at.is_(None))
            .group_by(ApiToken.user_id)
        )
    ).all()
    return dict(mailbox_rows), dict(token_rows)


def _developer_info(
    profile: DeveloperProfile,
    user: User,
    mailbox_counts: dict[int, int],
    token_counts: dict[int, int],
) -> dict:
    return {
        "id": profile.id,
        "userId": user.id,
        "username": user.username,
        "email": user.email,
        "status": profile.status,
        "mailboxQuota": profile.mailbox_quota,
        "quotaUsed": mailbox_counts.get(user.id, 0),
        "tokenCount": token_counts.get(user.id, 0),
        "approvedAt": profile.approved_at,
        "note": profile.note,
    }


async def _get_developer(db: AsyncSession, profile_id: int, *, lock: bool = False):
    stmt = (
        select(DeveloperProfile, User)
        .join(User, User.id == DeveloperProfile.user_id)
        .where(DeveloperProfile.id == profile_id)
    )
    if lock:
        stmt = stmt.with_for_update()
    row = (await db.execute(stmt)).one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Developer not found")
    return row


@router.get("/developers", response_model=AdminDeveloperListResponse)
async def list_developers(
    admin: User = Depends(get_admin_user),
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("admin-developers", 60, 60, scope="user"),
):
    rows = (
        await db.execute(
            select(DeveloperProfile, User)
            .join(User, User.id == DeveloperProfile.user_id)
            .order_by(DeveloperProfile.id)
        )
    ).all()
    mailbox_counts, token_counts = await _usage_maps(db)
    return {
        "developers": [
            _developer_info(profile, user, mailbox_counts, token_counts)
            for profile, user in rows
        ]
    }


@router.patch("/developers/{profile_id}", response_model=AdminDeveloperResponse)
async def update_developer(
    profile_id: int,
    req: AdminDeveloperUpdate,
    request: Request,
    admin: User = Depends(get_admin_user),
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("admin-developer-update", 30, 60, scope="user", fail_closed=True),
):
    profile, user = await _get_developer(db, profile_id, lock=True)
    used = (
        await db.execute(
            select(func.count()).select_from(ManagedMailbox).where(
                ManagedMailbox.owner_user_id == user.id
            )
        )
    ).scalar_one()
    audit_actions: list[tuple[str, dict]] = []
    if req.mailbox_quota is not None and req.mailbox_quota != profile.mailbox_quota:
        if req.mailbox_quota < used:
            raise HTTPException(status_code=409, detail=f"Quota cannot be below current usage ({used})")
        old_quota = profile.mailbox_quota
        profile.mailbox_quota = req.mailbox_quota
        audit_actions.append(
            (
                "admin.quota_change",
                {"profile_id": profile.id, "old_quota": old_quota, "new_quota": req.mailbox_quota},
            )
        )
    if req.status is not None and req.status != profile.status:
        old_status = profile.status
        profile.status = req.status
        revoked_count = 0
        if req.status == "suspended":
            result = await db.execute(
                update(ApiToken)
                .where(ApiToken.user_id == user.id, ApiToken.revoked_at.is_(None))
                .values(revoked_at=datetime.now(timezone.utc))
            )
            revoked_count = result.rowcount or 0
        audit_actions.append(
            (
                "admin.dev_suspend" if req.status == "suspended" else "admin.dev_resume",
                {
                    "profile_id": profile.id,
                    "old_status": old_status,
                    "new_status": req.status,
                    "revoked_tokens": revoked_count,
                },
            )
        )
    await db.commit()
    await db.refresh(profile)
    for action, detail in audit_actions:
        await safe_log_audit(
            db,
            action=action,
            detail=detail,
            user_id=admin.id,
            ip=_client_ip(request),
            commit=True,
        )
    mailbox_counts, token_counts = await _usage_maps(db)
    return {"developer": _developer_info(profile, user, mailbox_counts, token_counts)}


@router.post("/developers/{profile_id}/revoke-tokens", response_model=AdminTokenRevokeResponse)
async def revoke_developer_tokens(
    profile_id: int,
    request: Request,
    admin: User = Depends(get_admin_user),
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("admin-developer-revoke-tokens", 20, 60, scope="user", fail_closed=True),
):
    profile, user = await _get_developer(db, profile_id, lock=True)
    result = await db.execute(
        update(ApiToken)
        .where(ApiToken.user_id == user.id, ApiToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(timezone.utc))
    )
    count = result.rowcount or 0
    await db.commit()
    await safe_log_audit(
        db,
        action="admin.dev_revoke_tokens",
        detail={"profile_id": profile.id, "count": count},
        user_id=admin.id,
        ip=_client_ip(request),
        commit=True,
    )
    return {"status": "revoked", "count": count}


def _admin_mailbox_info(mailbox: ManagedMailbox, owner: User) -> dict:
    return {
        **mailbox_info(mailbox),
        "ownerUserId": owner.id,
        "ownerUsername": owner.username,
    }


@router.get("/managed-mailboxes", response_model=AdminManagedMailboxListResponse)
async def list_managed_mailboxes(
    owner: int | None = None,
    mailbox_status: str | None = Query(default=None, alias="status", pattern="^(active|suspended)$"),
    admin: User = Depends(get_admin_user),
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("admin-managed-mailboxes", 60, 60, scope="user"),
):
    stmt = select(ManagedMailbox, User).join(User, User.id == ManagedMailbox.owner_user_id)
    if owner is not None:
        stmt = stmt.where(ManagedMailbox.owner_user_id == owner)
    if mailbox_status is not None:
        stmt = stmt.where(ManagedMailbox.status == mailbox_status)
    rows = (await db.execute(stmt.order_by(ManagedMailbox.id))).all()
    return {
        "mailboxes": [_admin_mailbox_info(mailbox, user) for mailbox, user in rows],
        "total": len(rows),
    }


async def _get_managed_mailbox(db: AsyncSession, mailbox_id: int):
    row = (
        await db.execute(
            select(ManagedMailbox, User)
            .join(User, User.id == ManagedMailbox.owner_user_id)
            .where(ManagedMailbox.id == mailbox_id)
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Managed mailbox not found")
    return row


@router.patch("/managed-mailboxes/{mailbox_id}", response_model=AdminManagedMailboxResponse)
async def update_managed_mailbox(
    mailbox_id: int,
    req: AdminManagedMailboxUpdate,
    request: Request,
    admin: User = Depends(get_admin_user),
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("admin-managed-mailbox-update", 30, 60, scope="user", fail_closed=True),
):
    mailbox, owner = await _get_managed_mailbox(db, mailbox_id)
    old_status = mailbox.status
    if old_status != req.status:
        mailbox.status = req.status
        await db.commit()
        await db.refresh(mailbox)
        await safe_log_audit(
            db,
            action="admin.mailbox_suspend" if req.status == "suspended" else "admin.mailbox_resume",
            detail={"mailbox_id": mailbox.id, "old_status": old_status, "new_status": req.status},
            user_id=admin.id,
            ip=_client_ip(request),
            commit=True,
        )
    return {"mailbox": _admin_mailbox_info(mailbox, owner)}


@router.delete("/managed-mailboxes/{mailbox_id}", response_model=ManagedMailboxDeleteResponse)
async def delete_governed_mailbox(
    mailbox_id: int,
    request: Request,
    admin: User = Depends(get_admin_user),
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("admin-managed-mailbox-delete", 20, 60, scope="user", fail_closed=True),
):
    mailbox, owner = await _get_managed_mailbox(db, mailbox_id)
    address = mailbox.address
    try:
        await delete_managed_mailbox(db, mailbox)
    except ManagedMailboxOperationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    await safe_log_audit(
        db,
        action="admin.mailbox_delete",
        detail={"mailbox_id": mailbox_id, "address": address, "owner_user_id": owner.id},
        user_id=admin.id,
        ip=_client_ip(request),
        commit=True,
    )
    return {"status": "deleted"}


@router.get("/stats/overview", response_model=AdminStatsOverviewResponse)
async def get_admin_stats(
    admin: User = Depends(get_admin_user),
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("admin-stats", 60, 60, scope="user"),
):
    metrics = await get_dev_overview()
    total_developers = (await db.execute(select(func.count()).select_from(DeveloperProfile))).scalar_one()
    active_developers = (
        await db.execute(
            select(func.count()).select_from(DeveloperProfile).where(DeveloperProfile.status == "active")
        )
    ).scalar_one()
    managed_mailboxes = (await db.execute(select(func.count()).select_from(ManagedMailbox))).scalar_one()
    return {
        **metrics,
        "totalDevelopers": total_developers,
        "activeDevelopers": active_developers,
        "managedMailboxes": managed_mailboxes,
    }


@router.get("/stats/logs")
async def get_admin_api_logs(
    limit: int = 100,
    admin: User = Depends(get_admin_user),
    _: None = rate_limit("admin-api-logs", 60, 60, scope="user"),
):
    return {"logs": await get_dev_logs(limit=max(1, min(limit, 500)))}


@router.get("/stats/tokens")
async def get_admin_token_stats(
    admin: User = Depends(get_admin_user),
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("admin-token-stats", 60, 60, scope="user"),
):
    tokens = (
        await db.execute(select(ApiToken).order_by(ApiToken.id))
    ).scalars().all()
    result = []
    for token in tokens:
        result.append(
            {
                "tokenId": token.id,
                "tokenPrefix": token.prefix,
                "userId": token.user_id,
                **await get_dev_overview(token_id=token.id),
            }
        )
    return {"tokens": result}


@router.get("/health", response_model=AdminHealthResponse)
async def get_admin_health(
    admin: User = Depends(get_admin_user),
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("admin-health", 30, 60, scope="user"),
):
    services: dict[str, dict[str, str | None]] = {}
    try:
        await db.execute(text("SELECT 1"))
        services["database"] = {"status": "healthy", "detail": None}
    except Exception as exc:
        services["database"] = {"status": "down", "detail": type(exc).__name__}

    redis = get_redis()
    if redis is None:
        services["redis"] = {"status": "down", "detail": "unavailable"}
    else:
        try:
            await redis.ping()
            services["redis"] = {"status": "healthy", "detail": None}
        except Exception as exc:
            services["redis"] = {"status": "down", "detail": type(exc).__name__}

    try:
        await stalwart_admin.list_accounts()
        services["stalwart"] = {"status": "healthy", "detail": None}
    except Exception as exc:
        services["stalwart"] = {"status": "down", "detail": type(exc).__name__}

    overall = "healthy" if all(item["status"] == "healthy" for item in services.values()) else "degraded"
    return {"status": overall, "services": services}


@router.get("/outbox/metrics")
async def get_admin_outbox_metrics(
    admin: User = Depends(get_admin_user),
    _: None = rate_limit("admin-outbox-metrics", 30, 60, scope="user"),
):
    return await get_outbox_metrics()
