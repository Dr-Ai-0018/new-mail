"""审计日志辅助"""

from __future__ import annotations

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app import database
from app.models.audit_log import AuditLog

logger = logging.getLogger(__name__)


async def log_audit(
    db: AsyncSession,
    action: str,
    detail: dict | None = None,
    user_id: int | None = None,
    ip: str | None = None,
    commit: bool = False,
) -> AuditLog:
    entry = AuditLog(
        user_id=user_id,
        action=action,
        detail=detail or {},
        ip=ip,
    )
    db.add(entry)
    if commit:
        await db.commit()
        await db.refresh(entry)
    return entry


async def safe_log_audit(
    db: AsyncSession,
    action: str,
    detail: dict | None = None,
    user_id: int | None = None,
    ip: str | None = None,
    commit: bool = False,
) -> bool:
    try:
        if commit:
            async with database.get_session_factory()() as audit_db:
                await log_audit(
                    db=audit_db,
                    action=action,
                    detail=detail,
                    user_id=user_id,
                    ip=ip,
                    commit=True,
                )
        else:
            await log_audit(
                db=db,
                action=action,
                detail=detail,
                user_id=user_id,
                ip=ip,
                commit=False,
            )
        return True
    except Exception:
        logger.exception("Audit logging failed for action %s", action)
        return False
