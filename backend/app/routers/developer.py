"""Developer application and API-token self-service routes."""

from __future__ import annotations

import secrets
import string
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import desc, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_user
from app.middleware.rate_limit import rate_limit
from app.models.developer import ApiToken, DeveloperApplication, DeveloperProfile, ManagedMailbox
from app.models.user import User
from app.schemas.developer import (
    ApiTokenCreate,
    ApiTokenCreateResponse,
    ApiTokenListResponse,
    ApiTokenRevokeResponse,
    DeveloperApplicationCreate,
    DeveloperApplicationResponse,
    DevApiLogsResponse,
    DevStatsOverviewResponse,
    ManagedMailboxCreate,
    ManagedMailboxCreateResponse,
    ManagedMailboxDeleteResponse,
    ManagedMailboxListResponse,
)
from app.services.audit import safe_log_audit
from app.services.dev_auth import hash_api_token
from app.services.system_config import get_system_config_map
from app.services.dev_metrics import get_dev_logs, get_dev_overview
from app.services.managed_mailbox import (
    ManagedMailboxOperationError,
    create_managed_mailbox,
    delete_managed_mailbox,
    list_owned_mailboxes,
    mailbox_info,
)

router = APIRouter(tags=["developer"])
TOKEN_ALPHABET = string.ascii_letters + string.digits


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _as_utc(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


@router.post(
    "/users/developer/apply",
    response_model=DeveloperApplicationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def apply_for_developer(
    req: DeveloperApplicationCreate,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("developer-apply", 3, 3600, scope="user", fail_closed=True),
):
    profile = (
        await db.execute(select(DeveloperProfile).where(DeveloperProfile.user_id == user.id))
    ).scalar_one_or_none()
    if profile is not None:
        raise HTTPException(status_code=409, detail="Developer profile already exists")

    latest = (
        await db.execute(
            select(DeveloperApplication)
            .where(DeveloperApplication.user_id == user.id)
            .order_by(desc(DeveloperApplication.created_at), desc(DeveloperApplication.id))
            .limit(1)
        )
    ).scalar_one_or_none()
    if latest is not None and latest.status == "pending":
        raise HTTPException(status_code=409, detail="Pending application already exists")
    if latest is not None and latest.status == "rejected" and latest.reviewed_at is not None:
        config = await get_system_config_map(db)
        cooldown_days = int(config.get("developer_application_cooldown_days", 7))
        retry_at = _as_utc(latest.reviewed_at) + timedelta(days=cooldown_days)
        if datetime.now(timezone.utc) < retry_at:
            raise HTTPException(status_code=429, detail=f"Application cooldown until {retry_at.isoformat()}")

    application = DeveloperApplication(
        user_id=user.id,
        reason=req.reason,
        requested_quota=req.requested_quota,
    )
    db.add(application)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=409, detail="Pending application already exists") from exc
    await db.refresh(application)
    await safe_log_audit(
        db,
        action="dev.apply",
        detail={"application_id": application.id, "requested_quota": application.requested_quota},
        user_id=user.id,
        ip=_client_ip(request),
        commit=True,
    )
    return {"application": application}


@router.get("/users/developer/application", response_model=DeveloperApplicationResponse)
async def get_latest_developer_application(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("developer-application-get", 60, 60, scope="user"),
):
    application = (
        await db.execute(
            select(DeveloperApplication)
            .where(DeveloperApplication.user_id == user.id)
            .order_by(desc(DeveloperApplication.created_at), desc(DeveloperApplication.id))
            .limit(1)
        )
    ).scalar_one_or_none()
    return {"application": application}


def _new_api_token() -> str:
    return "kbm_" + "".join(secrets.choice(TOKEN_ALPHABET) for _ in range(40))


async def _require_active_profile(
    db: AsyncSession,
    user_id: int,
    *,
    lock: bool = False,
) -> DeveloperProfile:
    stmt = select(DeveloperProfile).where(DeveloperProfile.user_id == user_id)
    if lock:
        stmt = stmt.with_for_update()
    profile = (await db.execute(stmt)).scalar_one_or_none()
    if profile is None or profile.status != "active":
        raise HTTPException(status_code=403, detail="Active developer profile required")
    return profile


def _raise_mailbox_http_error(exc: ManagedMailboxOperationError) -> None:
    raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.post("/dev/tokens", response_model=ApiTokenCreateResponse, status_code=status.HTTP_201_CREATED)
async def create_api_token(
    req: ApiTokenCreate,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("developer-token-create", 10, 3600, scope="user", fail_closed=True),
):
    # 与用户注销/管理员 suspend 串行，避免检查 active 后并发签发漏网 token。
    await _require_active_profile(db, user.id, lock=True)
    plaintext = _new_api_token()
    now = datetime.now(timezone.utc)
    api_token = ApiToken(
        user_id=user.id,
        name=req.name,
        token_hash=hash_api_token(plaintext),
        prefix=plaintext[:12],
        scopes=req.scopes,
        expires_at=now + timedelta(days=req.expires_in_days) if req.expires_in_days else None,
        created_at=now,
    )
    db.add(api_token)
    await db.commit()
    await db.refresh(api_token)
    await safe_log_audit(
        db,
        action="dev.token_create",
        detail={"token_id": api_token.id, "prefix": api_token.prefix, "scopes": api_token.scopes},
        user_id=user.id,
        ip=_client_ip(request),
        commit=True,
    )
    return {"token": plaintext, "apiToken": api_token}


@router.get("/dev/tokens", response_model=ApiTokenListResponse)
async def list_api_tokens(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("developer-token-list", 60, 60, scope="user"),
):
    await _require_active_profile(db, user.id)
    tokens = (
        await db.execute(
            select(ApiToken).where(ApiToken.user_id == user.id).order_by(desc(ApiToken.created_at), desc(ApiToken.id))
        )
    ).scalars().all()
    return {"tokens": tokens}


@router.delete("/dev/tokens/{token_id}", response_model=ApiTokenRevokeResponse)
async def revoke_api_token(
    token_id: int,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("developer-token-revoke", 20, 3600, scope="user", fail_closed=True),
):
    await _require_active_profile(db, user.id)
    api_token = (
        await db.execute(select(ApiToken).where(ApiToken.id == token_id, ApiToken.user_id == user.id))
    ).scalar_one_or_none()
    if api_token is None:
        raise HTTPException(status_code=404, detail="API token not found")
    if api_token.revoked_at is None:
        api_token.revoked_at = datetime.now(timezone.utc)
        await db.commit()
    await safe_log_audit(
        db,
        action="dev.token_revoke",
        detail={"token_id": api_token.id, "prefix": api_token.prefix},
        user_id=user.id,
        ip=_client_ip(request),
        commit=True,
    )
    return {"status": "revoked"}


@router.get("/dev/mailboxes", response_model=ManagedMailboxListResponse)
async def list_console_mailboxes(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("developer-mailbox-list", 60, 60, scope="user"),
):
    profile = await _require_active_profile(db, user.id)
    mailboxes = await list_owned_mailboxes(db, user.id)
    return {
        "mailboxes": [mailbox_info(mailbox) for mailbox in mailboxes],
        "quotaUsed": len(mailboxes),
        "quotaLimit": profile.mailbox_quota,
    }


@router.post(
    "/dev/mailboxes",
    response_model=ManagedMailboxCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_console_mailbox(
    req: ManagedMailboxCreate,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("developer-mailbox-create", 10, 3600, scope="user", fail_closed=True),
):
    profile = await _require_active_profile(db, user.id)
    try:
        mailbox = await create_managed_mailbox(
            db,
            owner_user_id=user.id,
            profile_id=profile.id,
            localpart=req.localpart,
            label=req.label,
            created_via="developer_console",
        )
    except ManagedMailboxOperationError as exc:
        _raise_mailbox_http_error(exc)
    await safe_log_audit(
        db,
        action="dev.mailbox_create",
        detail={"mailbox_id": mailbox.id, "address": mailbox.address, "via": "console"},
        user_id=user.id,
        ip=_client_ip(request),
        commit=True,
    )
    return {"mailbox": mailbox_info(mailbox)}


@router.delete("/dev/mailboxes/{mailbox_id}", response_model=ManagedMailboxDeleteResponse)
async def delete_console_mailbox(
    mailbox_id: int,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("developer-mailbox-delete", 20, 3600, scope="user", fail_closed=True),
):
    await _require_active_profile(db, user.id)
    mailbox = (
        await db.execute(
            select(ManagedMailbox).where(
                ManagedMailbox.id == mailbox_id,
                ManagedMailbox.owner_user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if mailbox is None:
        raise HTTPException(status_code=404, detail="Mailbox not found")
    address = mailbox.address
    try:
        await delete_managed_mailbox(db, mailbox)
    except ManagedMailboxOperationError as exc:
        _raise_mailbox_http_error(exc)
    await safe_log_audit(
        db,
        action="dev.mailbox_delete",
        detail={"mailbox_id": mailbox_id, "address": address, "via": "console"},
        user_id=user.id,
        ip=_client_ip(request),
        commit=True,
    )
    return {"status": "deleted"}


@router.get("/dev/stats/overview", response_model=DevStatsOverviewResponse)
async def get_console_stats(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("developer-stats", 60, 60, scope="user"),
):
    await _require_active_profile(db, user.id)
    return await get_dev_overview(user_id=user.id)


@router.get("/dev/stats/logs", response_model=DevApiLogsResponse)
async def get_console_logs(
    limit: int = 100,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("developer-logs", 60, 60, scope="user"),
):
    await _require_active_profile(db, user.id)
    return {"logs": await get_dev_logs(user_id=user.id, limit=max(1, min(limit, 500)))}
