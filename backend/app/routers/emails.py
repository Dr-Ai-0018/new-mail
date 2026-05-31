"""邮件操作路由"""

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.deps import get_jmap_client
from app.middleware.rate_limit import rate_limit
from app.schemas.email import (
    EmailDetailResponse,
    EmailListResponse,
    IdentityListResponse,
    JmapRawResponse,
    MailboxListResponse,
    SendEmailRequest,
    SendEmailResponse,
)
from app.services.jmap_client import JMAPClient

router = APIRouter(prefix="/emails", tags=["emails"])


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
    mailbox_id: str,
    limit: int = Query(default=50, le=100),
    position: int = Query(default=0, ge=0),
    jmap: JMAPClient = Depends(get_jmap_client),
    _: None = rate_limit("emails-list", 60, 60, scope="user"),
):
    """获取邮件列表"""
    return await jmap.query_emails(mailbox_id=mailbox_id, limit=limit, position=position)


@router.get("/identities", response_model=IdentityListResponse)
async def list_identities(
    jmap: JMAPClient = Depends(get_jmap_client),
    _: None = rate_limit("emails-identities", 60, 60, scope="user"),
):
    """获取发信身份列表"""
    identities = await jmap.get_identities()
    return {"identities": identities}


@router.post("/send", response_model=SendEmailResponse, status_code=status.HTTP_200_OK)
async def send_email(
    req: SendEmailRequest,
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

    result = await jmap.send_email(
        identity_id=default_identity["id"],
        from_email=default_identity["email"],
        to=[recipient.model_dump(exclude_none=True) for recipient in req.to],
        cc=[recipient.model_dump(exclude_none=True) for recipient in req.cc],
        bcc=[recipient.model_dump(exclude_none=True) for recipient in req.bcc],
        subject=req.subject,
        text_body=req.text_body,
        html_body=req.html_body,
        in_reply_to=in_reply_to,
        references=references,
    )
    return {
        "status": "sent",
        "email_id": jmap.extract_sent_email_id(result),
    }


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
    """永久删除邮件"""
    return await jmap.delete_email(email_id)
