"""邮件操作路由"""

from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from starlette.background import BackgroundTask
from fastapi.responses import StreamingResponse

from app.database import get_db
from app.deps import get_current_user, get_jmap_client
from app.middleware.rate_limit import rate_limit
from app.models.user import User
from app.schemas.email import (
    ALLOWED_ATTACHMENT_TYPES,
    AttachmentUploadResponse,
    BatchEmailActionRequest,
    BatchEmailActionResponse,
    CancelOutboxResponse,
    EmailFilterDeleteResponse,
    EmailFilterListResponse,
    EmailFilterResponse,
    EmailFilterRule,
    EmailFilterRulePayload,
    EmailDetailResponse,
    EmailListResponse,
    EmailThreadResponse,
    IdentityListResponse,
    JmapRawResponse,
    MailboxListResponse,
    SaveDraftRequest,
    SaveDraftResponse,
    SendEmailRequest,
    SendEmailResponse,
    sanitize_attachment_name,
)
from app.services.audit import safe_log_audit
from app.services.delayed_send import (
    OutboxAlreadySentError,
    OutboxNotFoundError,
    OutboxUnavailableError,
    cancel_delayed_email,
    enqueue_delayed_email,
)
from app.services.jmap_client import JMAPClient

router = APIRouter(prefix="/emails", tags=["emails"])
UPLOAD_CHUNK_SIZE = 1024 * 1024
MAX_ATTACHMENT_SIZE = 25 * 1024 * 1024


@router.get("/mailboxes", response_model=MailboxListResponse)
async def list_mailboxes(
    jmap: JMAPClient = Depends(get_jmap_client),
    _: None = rate_limit("emails-mailboxes", 60, 60, scope="user"),
):
    """获取邮箱文件夹列表"""
    mailboxes = await jmap.get_mailboxes()
    return {"mailboxes": mailboxes}


@router.get("/list", response_model=EmailListResponse)
async def list_emails(
    mailbox_id: str | None = None,
    limit: int = Query(default=50, le=100),
    position: int = Query(default=0, ge=0),
    flagged: bool | None = Query(default=None),
    unread: bool | None = Query(default=None),
    has_attachment: bool | None = Query(default=None, alias="hasAttachment"),
    jmap: JMAPClient = Depends(get_jmap_client),
    _: None = rate_limit("emails-list", 60, 60, scope="user"),
):
    """获取邮件列表"""
    if mailbox_id is None and flagged is None and unread is None and has_attachment is None:
        raise HTTPException(status_code=400, detail="At least one filter is required")
    return await jmap.query_emails(
        mailbox_id=mailbox_id,
        limit=limit,
        position=position,
        flagged=flagged,
        unread=unread,
        has_attachment=has_attachment,
    )


@router.get("/identities", response_model=IdentityListResponse)
async def list_identities(
    jmap: JMAPClient = Depends(get_jmap_client),
    _: None = rate_limit("emails-identities", 60, 60, scope="user"),
):
    """获取发信身份列表"""
    identities = await jmap.get_identities()
    return {"identities": identities}


@router.post(
    "/send",
    response_model=SendEmailResponse,
    response_model_exclude_none=True,
    status_code=status.HTTP_200_OK,
)
async def send_email(
    req: SendEmailRequest,
    user: User = Depends(get_current_user),
    db=Depends(get_db),
    jmap: JMAPClient = Depends(get_jmap_client),
    _: None = rate_limit("emails-send", 20, 60, scope="user"),
):
    """发送邮件"""
    identities = await jmap.get_identities()
    if not identities:
        raise HTTPException(status_code=400, detail="No sender identity available")

    default_identity = identities[0]
    in_reply_to: list[str] | None = None
    references: list[str] | None = None
    if req.in_reply_to_id:
        original_email = await jmap.get_email(req.in_reply_to_id)
        if not original_email:
            raise HTTPException(status_code=404, detail="Reply target email not found")
        message_ids = original_email.get("messageId") or []
        if message_ids:
            in_reply_to = [message_ids[-1]]
            references = list(dict.fromkeys([*(original_email.get("references") or []), message_ids[-1]]))

    send_payload = {
        "identity_id": default_identity["id"],
        "from_email": default_identity["email"],
        "to": [recipient.model_dump(exclude_none=True, mode="json") for recipient in req.to],
        "cc": [recipient.model_dump(exclude_none=True, mode="json") for recipient in req.cc],
        "bcc": [recipient.model_dump(exclude_none=True, mode="json") for recipient in req.bcc],
        "subject": req.subject,
        "text_body": req.text_body,
        "html_body": req.html_body,
        "in_reply_to": in_reply_to,
        "references": references,
        "attachments": [
            attachment.model_dump(by_alias=True, exclude_none=True, mode="json")
            for attachment in req.attachments
        ],
    }
    delay_seconds = int((user.settings or {}).get("sendDelaySeconds", 5))
    if delay_seconds > 0:
        outbox_id = str(uuid4())
        send_at = datetime.now(timezone.utc) + timedelta(seconds=delay_seconds)
        try:
            await enqueue_delayed_email(
                outbox_id=outbox_id,
                user_id=user.id,
                send_at=send_at,
                send_payload=send_payload,
                original_message=req.model_dump(by_alias=True, mode="json"),
            )
        except OutboxUnavailableError as exc:
            raise HTTPException(status_code=503, detail="Delayed send queue unavailable") from exc
        await safe_log_audit(
            db,
            action="email.send_scheduled",
            detail={
                "subject": req.subject,
                "to_count": len(req.to),
                "cc_count": len(req.cc),
                "bcc_count": len(req.bcc),
                "outbox_id": outbox_id,
            },
            user_id=user.id,
            commit=True,
        )
        return {
            "status": "queued",
            "outboxId": outbox_id,
            "sendAt": send_at.isoformat().replace("+00:00", "Z"),
        }

    result = await jmap.send_email(**send_payload)
    sent_email_id = jmap.extract_sent_email_id(result)
    await safe_log_audit(
        db,
        action="email.send",
        detail={
            "subject": req.subject,
            "to_count": len(req.to),
            "cc_count": len(req.cc),
            "bcc_count": len(req.bcc),
            "email_id": sent_email_id,
        },
        user_id=user.id,
        commit=True,
    )
    return {"status": "sent", "email_id": sent_email_id}


@router.post("/drafts", response_model=SaveDraftResponse, status_code=status.HTTP_200_OK)
async def save_draft(
    req: SaveDraftRequest,
    jmap: JMAPClient = Depends(get_jmap_client),
    _: None = rate_limit("emails-drafts", 60, 60, scope="user"),
):
    draft_id = await jmap.save_draft(
        to=[recipient.model_dump(exclude_none=True) for recipient in req.to],
        cc=[recipient.model_dump(exclude_none=True) for recipient in req.cc],
        bcc=[recipient.model_dump(exclude_none=True) for recipient in req.bcc],
        subject=req.subject,
        text_body=req.text_body,
        html_body=req.html_body,
        attachments=[attachment.model_dump(by_alias=True, exclude_none=True) for attachment in req.attachments],
    )
    return {"draftId": draft_id}


@router.get("/threads/{email_id}", response_model=EmailThreadResponse)
async def get_email_thread(
    email_id: str,
    jmap: JMAPClient = Depends(get_jmap_client),
    _: None = rate_limit("emails-threads", 60, 60, scope="user"),
):
    """获取某封邮件所属线程的全部邮件"""
    thread = await jmap.get_thread_emails(email_id)
    if not thread:
        raise HTTPException(status_code=404, detail="Email not found")
    return thread


@router.post("/batch", response_model=BatchEmailActionResponse)
async def batch_email_action(
    req: BatchEmailActionRequest,
    jmap: JMAPClient = Depends(get_jmap_client),
    _: None = rate_limit("emails-batch", 60, 60, scope="user"),
):
    """批量操作邮件"""
    if req.action == "read":
        return await jmap.batch_update_emails({email_id: {"keywords/$seen": True} for email_id in req.ids})
    if req.action == "unread":
        return await jmap.batch_update_emails({email_id: {"keywords/$seen": None} for email_id in req.ids})
    if req.action == "star":
        return await jmap.batch_update_emails({email_id: {"keywords/$flagged": True} for email_id in req.ids})
    if req.action == "unstar":
        return await jmap.batch_update_emails({email_id: {"keywords/$flagged": None} for email_id in req.ids})
    if req.action == "move":
        if not req.target_mailbox_id:
            raise HTTPException(status_code=400, detail="target_mailbox_id is required for move")
        return await jmap.batch_move_like_action(req.ids, req.target_mailbox_id)
    if req.action == "archive":
        archive_mailbox = await jmap.ensure_mailbox_by_role("archive", "Archive")
        return await jmap.batch_move_like_action(req.ids, archive_mailbox["id"])
    if req.action == "delete":
        trash_mailbox = await jmap.get_mailbox_by_role("trash")
        if not trash_mailbox:
            raise HTTPException(status_code=404, detail="Trash mailbox not found")
        return await jmap.batch_move_like_action(req.ids, trash_mailbox["id"])
    raise HTTPException(status_code=400, detail="Unsupported batch action")


@router.get("/filters", response_model=EmailFilterListResponse)
async def list_filters(
    jmap: JMAPClient = Depends(get_jmap_client),
    _: None = rate_limit("emails-filters-list", 60, 60, scope="user"),
):
    """列出邮件过滤规则"""
    return {"filters": await jmap.list_filter_rules()}


@router.post("/filters", response_model=EmailFilterResponse, status_code=status.HTTP_201_CREATED)
async def create_filter(
    req: EmailFilterRulePayload,
    jmap: JMAPClient = Depends(get_jmap_client),
    _: None = rate_limit("emails-filters-create", 60, 60, scope="user"),
):
    """创建邮件过滤规则"""
    rules = await jmap.list_filter_rules()
    new_rule = EmailFilterRule(
        id=str(uuid4()),
        **req.model_dump(),
    ).model_dump(by_alias=True)
    rules.append(new_rule)
    await jmap.upsert_filter_rules(rules)
    return {"filter": new_rule}


@router.patch("/filters/{filter_id}", response_model=EmailFilterResponse)
async def update_filter(
    filter_id: str,
    req: EmailFilterRulePayload,
    jmap: JMAPClient = Depends(get_jmap_client),
    _: None = rate_limit("emails-filters-update", 60, 60, scope="user"),
):
    """更新邮件过滤规则"""
    rules = await jmap.list_filter_rules()
    for index, rule in enumerate(rules):
        if rule["id"] == filter_id:
            updated_rule = EmailFilterRule(id=filter_id, **req.model_dump()).model_dump(by_alias=True)
            rules[index] = updated_rule
            await jmap.upsert_filter_rules(rules)
            return {"filter": updated_rule}
    raise HTTPException(status_code=404, detail="Filter not found")


@router.delete("/filters/{filter_id}", response_model=EmailFilterDeleteResponse)
async def delete_filter(
    filter_id: str,
    jmap: JMAPClient = Depends(get_jmap_client),
    _: None = rate_limit("emails-filters-delete", 60, 60, scope="user"),
):
    """删除邮件过滤规则"""
    rules = await jmap.list_filter_rules()
    remaining_rules = [rule for rule in rules if rule["id"] != filter_id]
    if len(remaining_rules) == len(rules):
        raise HTTPException(status_code=404, detail="Filter not found")
    await jmap.upsert_filter_rules(remaining_rules)
    return {"status": "ok"}


@router.post(
    "/attachments/upload",
    response_model=AttachmentUploadResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_attachment(
    file: UploadFile = File(...),
    jmap: JMAPClient = Depends(get_jmap_client),
    _: None = rate_limit("emails-attachments-upload", 20, 60, scope="user"),
):
    """上传附件到 JMAP blob 存储"""
    content_type = file.content_type or ""
    if content_type not in ALLOWED_ATTACHMENT_TYPES:
        raise HTTPException(status_code=415, detail="不支持的附件类型")

    buffer = bytearray()
    while True:
        chunk = await file.read(UPLOAD_CHUNK_SIZE)
        if not chunk:
            break
        buffer.extend(chunk)
        if len(buffer) > MAX_ATTACHMENT_SIZE:
            raise HTTPException(status_code=413, detail="附件不能超过 25MB")

    filename = sanitize_attachment_name(file.filename or "attachment.bin")
    result = await jmap.upload_blob(
        filename=filename,
        content_type=content_type,
        content=bytes(buffer),
    )
    return {
        "blobId": result["blobId"],
        "type": result["type"],
        "size": result["size"],
        "name": filename,
    }


@router.post("/outbox/{outbox_id}/cancel", response_model=CancelOutboxResponse)
async def cancel_outbox_email(
    outbox_id: str,
    user: User = Depends(get_current_user),
    db=Depends(get_db),
    _: None = rate_limit("emails-outbox-cancel", 20, 60, scope="user", fail_closed=True),
):
    try:
        message = await cancel_delayed_email(outbox_id=outbox_id, user_id=user.id)
    except OutboxAlreadySentError as exc:
        raise HTTPException(status_code=409, detail="already_sent") from exc
    except OutboxNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Outbox item not found") from exc
    except OutboxUnavailableError as exc:
        raise HTTPException(status_code=503, detail="Delayed send queue unavailable") from exc
    await safe_log_audit(
        db,
        action="email.send_cancel",
        detail={"outbox_id": outbox_id},
        user_id=user.id,
        commit=True,
    )
    return {"status": "cancelled", "outboxId": outbox_id, "message": message}


@router.get("/{email_id}/attachments/{blob_id}")
async def download_attachment(
    email_id: str,
    blob_id: str,
    jmap: JMAPClient = Depends(get_jmap_client),
    _: None = rate_limit("emails-attachments-download", 60, 60, scope="user"),
):
    """下载附件 blob"""
    email = await jmap.get_email(email_id)
    if not email:
        raise HTTPException(status_code=404, detail="Email not found")

    attachment = next(
        (item for item in email.get("attachments", []) if item.get("blobId") == blob_id),
        None,
    )
    if not attachment:
        raise HTTPException(status_code=404, detail="Attachment not found")

    content_type = attachment.get("type") or "application/octet-stream"
    name = attachment.get("name") or "attachment.bin"
    response = await jmap.download_blob(
        blob_id=blob_id,
        name=name,
        content_type=content_type,
    )
    filename = sanitize_attachment_name(Path(name).name or "attachment.bin")

    async def cleanup() -> None:
        await response.aclose()

    return StreamingResponse(
        response.aiter_bytes(),
        media_type=response.headers.get("Content-Type", content_type),
        headers={
            "Content-Disposition": jmap.build_content_disposition(filename),
        },
        background=BackgroundTask(cleanup),
    )


@router.get("/{email_id}", response_model=EmailDetailResponse)
async def get_email(
    email_id: str,
    jmap: JMAPClient = Depends(get_jmap_client),
    _: None = rate_limit("emails-detail", 60, 60, scope="user"),
):
    """获取邮件详情"""
    email = await jmap.get_email(email_id)
    if not email:
        raise HTTPException(status_code=404, detail="Email not found")
    return {"email": email}


@router.post("/search", response_model=EmailListResponse)
async def search_emails(
    query: str = Query(min_length=1),
    limit: int = Query(default=50, le=100),
    jmap: JMAPClient = Depends(get_jmap_client),
    _: None = rate_limit("emails-search", 60, 60, scope="user"),
):
    """搜索邮件"""
    return await jmap.search_emails(query=query, limit=limit)


@router.patch("/{email_id}/read", response_model=JmapRawResponse)
async def mark_read(
    email_id: str,
    jmap: JMAPClient = Depends(get_jmap_client),
    _: None = rate_limit("emails-read", 60, 60, scope="user"),
):
    """标记已读"""
    return await jmap.update_email(email_id, {"keywords/$seen": True})


@router.patch("/{email_id}/unread", response_model=JmapRawResponse)
async def mark_unread(
    email_id: str,
    jmap: JMAPClient = Depends(get_jmap_client),
    _: None = rate_limit("emails-unread", 60, 60, scope="user"),
):
    """标记未读"""
    return await jmap.update_email(email_id, {"keywords/$seen": None})


@router.patch("/{email_id}/star", response_model=JmapRawResponse)
async def star_email(
    email_id: str,
    jmap: JMAPClient = Depends(get_jmap_client),
    _: None = rate_limit("emails-star", 60, 60, scope="user"),
):
    """收藏邮件"""
    return await jmap.set_flagged(email_id, flagged=True)


@router.patch("/{email_id}/unstar", response_model=JmapRawResponse)
async def unstar_email(
    email_id: str,
    jmap: JMAPClient = Depends(get_jmap_client),
    _: None = rate_limit("emails-unstar", 60, 60, scope="user"),
):
    """取消收藏邮件"""
    return await jmap.set_flagged(email_id, flagged=False)


@router.patch("/{email_id}/archive", response_model=JmapRawResponse)
async def archive_email(
    email_id: str,
    jmap: JMAPClient = Depends(get_jmap_client),
    _: None = rate_limit("emails-archive", 60, 60, scope="user"),
):
    """归档邮件"""
    return await jmap.archive_email(email_id)


@router.patch("/{email_id}/move", response_model=JmapRawResponse)
async def move_email(
    email_id: str,
    from_mailbox: str = Query(),
    to_mailbox: str = Query(),
    jmap: JMAPClient = Depends(get_jmap_client),
    _: None = rate_limit("emails-move", 60, 60, scope="user"),
):
    """移动邮件到指定文件夹"""
    return await jmap.update_email(email_id, {
        f"mailboxIds/{from_mailbox}": None,
        f"mailboxIds/{to_mailbox}": True,
    })


@router.delete("/{email_id}", response_model=JmapRawResponse)
async def delete_email(
    email_id: str,
    jmap: JMAPClient = Depends(get_jmap_client),
    _: None = rate_limit("emails-delete", 60, 60, scope="user"),
):
    """将邮件移入垃圾桶；永久删除仅允许垃圾桶清理流程执行。"""
    return await jmap.trash_email(email_id)
