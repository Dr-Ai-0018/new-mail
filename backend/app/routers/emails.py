"""邮件操作路由"""

from fastapi import APIRouter, Depends, Query

from app.deps import get_jmap_client
from app.services.jmap_client import JMAPClient

router = APIRouter(prefix="/emails", tags=["emails"])


@router.get("/mailboxes")
async def list_mailboxes(jmap: JMAPClient = Depends(get_jmap_client)):
    """获取邮箱文件夹列表"""
    mailboxes = await jmap.get_mailboxes()
    return {"mailboxes": mailboxes}


@router.get("/list")
async def list_emails(
    mailbox_id: str,
    limit: int = Query(default=50, le=100),
    position: int = Query(default=0, ge=0),
    jmap: JMAPClient = Depends(get_jmap_client),
):
    """获取邮件列表"""
    return await jmap.query_emails(mailbox_id=mailbox_id, limit=limit, position=position)


@router.get("/{email_id}")
async def get_email(email_id: str, jmap: JMAPClient = Depends(get_jmap_client)):
    """获取邮件详情"""
    email = await jmap.get_email(email_id)
    if not email:
        return {"error": "Email not found"}
    return {"email": email}


@router.post("/search")
async def search_emails(
    query: str = Query(min_length=1),
    limit: int = Query(default=50, le=100),
    jmap: JMAPClient = Depends(get_jmap_client),
):
    """搜索邮件"""
    return await jmap.search_emails(query=query, limit=limit)


@router.patch("/{email_id}/read")
async def mark_read(email_id: str, jmap: JMAPClient = Depends(get_jmap_client)):
    """标记已读"""
    return await jmap.update_email(email_id, {"keywords/$seen": True})


@router.patch("/{email_id}/unread")
async def mark_unread(email_id: str, jmap: JMAPClient = Depends(get_jmap_client)):
    """标记未读"""
    return await jmap.update_email(email_id, {"keywords/$seen": None})


@router.patch("/{email_id}/move")
async def move_email(
    email_id: str,
    from_mailbox: str = Query(),
    to_mailbox: str = Query(),
    jmap: JMAPClient = Depends(get_jmap_client),
):
    """移动邮件到指定文件夹"""
    return await jmap.update_email(email_id, {
        f"mailboxIds/{from_mailbox}": None,
        f"mailboxIds/{to_mailbox}": True,
    })


@router.delete("/{email_id}")
async def delete_email(email_id: str, jmap: JMAPClient = Depends(get_jmap_client)):
    """永久删除邮件"""
    return await jmap.delete_email(email_id)
