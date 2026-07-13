"""Developer API v1 mailbox and message endpoints."""

from __future__ import annotations

import base64
import logging
import time

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.exceptions import RequestValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.exceptions import DevApiError, StalwartError
from app.models.developer import DeveloperProfile, ManagedMailbox
from app.schemas.developer import (
    DevMessageBatchRequest,
    DevMessageBatchResponse,
    DevMessageDeleteResponse,
    DevMessageDetailResponse,
    DevMessageListResponse,
    DevMessageSendRequest,
    DevMessageSendResponse,
    DevPingResponse,
    ManagedMailboxCreate,
    ManagedMailboxCreateResponse,
    ManagedMailboxDeleteResponse,
    ManagedMailboxListResponse,
)
from app.services.audit import safe_log_audit
from app.services.dev_auth import DevAuthContext, get_dev_auth_context, require_dev_scope
from app.services.dev_rate_limit import enforce_dev_request_limit, enforce_developer_send_limit
from app.services.dev_metrics import record_dev_request, record_dev_send
from app.services.managed_mailbox import (
    ManagedMailboxOperationError,
    build_managed_jmap_client,
    create_managed_mailbox,
    delete_managed_mailbox,
    list_owned_mailboxes,
    mailbox_info,
)

logger = logging.getLogger(__name__)


async def _dev_request_limit(
    context: DevAuthContext = Depends(get_dev_auth_context),
    db: AsyncSession = Depends(get_db),
) -> None:
    await enforce_dev_request_limit(context, db)


async def _dev_metrics_dependency(
    request: Request,
    context: DevAuthContext = Depends(get_dev_auth_context),
):
    started = time.perf_counter()
    status_code = 500
    try:
        yield
    except DevApiError as exc:
        status_code = exc.status_code
        raise
    except HTTPException as exc:
        status_code = exc.status_code
        raise
    except RequestValidationError:
        status_code = 422
        raise
    except (StalwartError, httpx.HTTPStatusError):
        # Dev API 的全局异常契约会把邮件服务/JMAP 上游故障统一映射为 502。
        status_code = 502
        raise
    except Exception:
        status_code = 500
        raise
    else:
        route = request.scope.get("route")
        status_code = getattr(route, "status_code", None) or 200
    finally:
        await record_dev_request(
            context,
            method=request.method,
            path=request.url.path,
            status=status_code,
            latency_ms=(time.perf_counter() - started) * 1000,
        )

router = APIRouter(
    prefix="/api/dev/v1",
    tags=["dev-api"],
    dependencies=[
        Depends(get_dev_auth_context),
        Depends(_dev_request_limit),
        Depends(_dev_metrics_dependency),
    ],
)


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _managed_jmap(mailbox: ManagedMailbox):
    try:
        return build_managed_jmap_client(mailbox)
    except Exception:
        logger.exception("Managed mailbox credential load failed for mailbox %s", mailbox.id)
        raise DevApiError("upstream_error", "Mailbox credentials are unavailable", 502)


async def _owned_mailbox(
    db: AsyncSession,
    context: DevAuthContext,
    mailbox_id: int,
    *,
    require_active: bool = True,
) -> ManagedMailbox:
    mailbox = (
        await db.execute(
            select(ManagedMailbox).where(
                ManagedMailbox.id == mailbox_id,
                ManagedMailbox.owner_user_id == context.user_id,
            )
        )
    ).scalar_one_or_none()
    if mailbox is None:
        raise DevApiError("not_found", "Mailbox not found", 404)
    if require_active and mailbox.status != "active":
        raise DevApiError("mailbox_suspended", "Mailbox is suspended", 403)
    return mailbox


def _encode_cursor(position: int) -> str:
    return base64.urlsafe_b64encode(str(position).encode()).decode().rstrip("=")


def _decode_cursor(cursor: str | None) -> int:
    if cursor is None:
        return 0
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        position = int(base64.urlsafe_b64decode(padded).decode())
    except (ValueError, UnicodeDecodeError):
        raise DevApiError("validation_error", "Invalid cursor", 422)
    if position < 0:
        raise DevApiError("validation_error", "Invalid cursor", 422)
    return position


async def _resolve_folder(jmap, folder: str | None) -> str | None:
    if not folder:
        return None
    mailboxes = await jmap.get_mailboxes()
    folded = folder.casefold()
    for mailbox in mailboxes:
        if mailbox.get("id") == folder:
            return mailbox["id"]
        if str(mailbox.get("role") or "").casefold() == folded:
            return mailbox["id"]
        if str(mailbox.get("name") or "").casefold() == folded:
            return mailbox["id"]
    raise DevApiError("not_found", "Folder not found", 404)


@router.get("/ping", response_model=DevPingResponse)
async def dev_api_ping(context: DevAuthContext = Depends(require_dev_scope("mailboxes:read"))):
    return {"status": "ok", "developerId": context.profile_id, "userId": context.user_id}


@router.get("/mailboxes", response_model=ManagedMailboxListResponse)
async def list_mailboxes(
    context: DevAuthContext = Depends(require_dev_scope("mailboxes:read")),
    db: AsyncSession = Depends(get_db),
):
    profile = await db.get(DeveloperProfile, context.profile_id)
    mailboxes = await list_owned_mailboxes(db, context.user_id)
    return ManagedMailboxListResponse(
        mailboxes=[mailbox_info(item) for item in mailboxes],
        quotaUsed=len(mailboxes),
        quotaLimit=profile.mailbox_quota,
    )


@router.post(
    "/mailboxes",
    response_model=ManagedMailboxCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_mailbox(
    req: ManagedMailboxCreate,
    request: Request,
    context: DevAuthContext = Depends(require_dev_scope("mailboxes:write")),
    db: AsyncSession = Depends(get_db),
):
    try:
        mailbox = await create_managed_mailbox(
            db,
            owner_user_id=context.user_id,
            profile_id=context.profile_id,
            localpart=req.localpart,
            label=req.label,
            created_via="dev_api",
        )
    except ManagedMailboxOperationError as exc:
        raise DevApiError(exc.code, exc.message, exc.status_code) from exc

    await safe_log_audit(
        db,
        action="dev.mailbox_create",
        detail={"mailbox_id": mailbox.id, "address": mailbox.address},
        user_id=context.user_id,
        ip=_client_ip(request),
        commit=True,
    )
    return ManagedMailboxCreateResponse(mailbox=mailbox_info(mailbox))


@router.delete("/mailboxes/{mailbox_id}", response_model=ManagedMailboxDeleteResponse)
async def delete_mailbox(
    mailbox_id: int,
    request: Request,
    context: DevAuthContext = Depends(require_dev_scope("mailboxes:write")),
    db: AsyncSession = Depends(get_db),
):
    mailbox = await _owned_mailbox(db, context, mailbox_id, require_active=False)
    mailbox_address = mailbox.address
    try:
        await delete_managed_mailbox(db, mailbox)
    except ManagedMailboxOperationError as exc:
        raise DevApiError(exc.code, exc.message, exc.status_code) from exc
    await safe_log_audit(
        db,
        action="dev.mailbox_delete",
        detail={"mailbox_id": mailbox_id, "address": mailbox_address},
        user_id=context.user_id,
        ip=_client_ip(request),
        commit=True,
    )
    return {"status": "deleted"}


@router.get("/mailboxes/{mailbox_id}/messages", response_model=DevMessageListResponse)
async def list_messages(
    mailbox_id: int,
    folder: str | None = None,
    unread: bool | None = None,
    q: str | None = Query(default=None, max_length=500),
    limit: int = Query(default=50, ge=1, le=100),
    cursor: str | None = None,
    context: DevAuthContext = Depends(require_dev_scope("messages:read")),
    db: AsyncSession = Depends(get_db),
):
    mailbox = await _owned_mailbox(db, context, mailbox_id)
    jmap = _managed_jmap(mailbox)
    position = _decode_cursor(cursor)
    folder_id = await _resolve_folder(jmap, folder)
    if q:
        result = await jmap.search_emails(
            q,
            mailbox_id=folder_id,
            unread=unread,
            limit=limit,
            position=position,
        )
        messages = result["emails"]
        total = result["total"]
    else:
        result = await jmap.query_emails(
            mailbox_id=folder_id,
            unread=unread,
            limit=limit,
            position=position,
        )
        messages = result["emails"]
        total = result["total"]
    next_position = position + len(messages)
    return {
        "messages": messages,
        "total": total,
        "nextCursor": _encode_cursor(next_position) if next_position < total else None,
    }


@router.get("/mailboxes/{mailbox_id}/messages/{message_id}", response_model=DevMessageDetailResponse)
async def get_message(
    mailbox_id: int,
    message_id: str,
    context: DevAuthContext = Depends(require_dev_scope("messages:read")),
    db: AsyncSession = Depends(get_db),
):
    mailbox = await _owned_mailbox(db, context, mailbox_id)
    message = await _managed_jmap(mailbox).get_email(message_id)
    if message is None:
        raise DevApiError("not_found", "Message not found", 404)
    return {"message": message}


@router.delete("/mailboxes/{mailbox_id}/messages/{message_id}", response_model=DevMessageDeleteResponse)
async def delete_message(
    mailbox_id: int,
    message_id: str,
    context: DevAuthContext = Depends(require_dev_scope("messages:write")),
    db: AsyncSession = Depends(get_db),
):
    mailbox = await _owned_mailbox(db, context, mailbox_id)
    jmap = _managed_jmap(mailbox)
    if await jmap.get_email(message_id) is None:
        raise DevApiError("not_found", "Message not found", 404)
    await jmap.delete_email(message_id)
    return {"status": "deleted"}


@router.post("/mailboxes/{mailbox_id}/messages/send", response_model=DevMessageSendResponse)
async def send_message(
    mailbox_id: int,
    req: DevMessageSendRequest,
    context: DevAuthContext = Depends(require_dev_scope("messages:send")),
    db: AsyncSession = Depends(get_db),
):
    mailbox = await _owned_mailbox(db, context, mailbox_id)
    await enforce_developer_send_limit(context, db)
    jmap = _managed_jmap(mailbox)
    identities = await jmap.get_identities()
    identity = next((item for item in identities if item.get("email") == mailbox.address), None)
    identity = identity or (identities[0] if identities else None)
    if identity is None:
        raise DevApiError("upstream_error", "Mailbox has no sending identity", 502)
    result = await jmap.send_email(
        identity_id=identity["id"],
        from_email=mailbox.address,
        to=[{"email": str(item)} for item in req.to],
        cc=[{"email": str(item)} for item in req.cc],
        subject=req.subject,
        text_body=req.text_body,
        html_body=req.html_body,
    )
    await record_dev_send(context.user_id)
    return {"status": "sent", "messageId": jmap.extract_sent_email_id(result)}


@router.post("/mailboxes/{mailbox_id}/messages/batch", response_model=DevMessageBatchResponse)
async def batch_messages(
    mailbox_id: int,
    req: DevMessageBatchRequest,
    context: DevAuthContext = Depends(require_dev_scope("messages:write")),
    db: AsyncSession = Depends(get_db),
):
    mailbox = await _owned_mailbox(db, context, mailbox_id)
    jmap = _managed_jmap(mailbox)
    if req.action == "delete":
        return await jmap.batch_destroy_emails(req.ids)
    if req.action == "move":
        folder_id = await _resolve_folder(jmap, req.folder)
        return await jmap.batch_move_like_action(req.ids, folder_id)
    seen = req.action == "read"
    updates = {message_id: {"keywords/$seen": True if seen else None} for message_id in req.ids}
    return await jmap.batch_update_emails(updates)
