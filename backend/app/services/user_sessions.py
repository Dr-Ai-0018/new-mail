"""Helpers for creating, rotating, and revoking user login sessions."""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone

from fastapi import Request
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user_session import UserSession


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def build_device_label(user_agent: str) -> str:
    ua = user_agent.lower()
    if "edg/" in ua:
        browser = "Edge"
    elif "chrome/" in ua or "crios/" in ua:
        browser = "Chrome"
    elif "firefox/" in ua or "fxios/" in ua:
        browser = "Firefox"
    elif "safari/" in ua:
        browser = "Safari"
    else:
        browser = "Unknown browser"

    if "windows" in ua:
        platform = "Windows"
    elif "android" in ua:
        platform = "Android"
    elif "iphone" in ua or "ipad" in ua:
        platform = "iOS"
    elif "mac os" in ua or "macintosh" in ua:
        platform = "macOS"
    elif "linux" in ua:
        platform = "Linux"
    else:
        platform = "Unknown device"
    return f"{browser} on {platform}"


def request_ip(request: Request | None) -> str:
    if request is None or request.client is None:
        return ""
    return request.client.host


async def create_user_session(
    db: AsyncSession,
    *,
    session_id: str,
    user_id: int,
    refresh_token: str,
    request: Request | None,
) -> UserSession:
    session = UserSession(
        id=session_id,
        user_id=user_id,
        refresh_token_hash=hash_refresh_token(refresh_token),
        device_label=build_device_label(request.headers.get("user-agent", "") if request else ""),
        ip=request_ip(request),
    )
    db.add(session)
    await db.commit()
    await db.refresh(session)
    return session


async def rotate_user_session(
    db: AsyncSession,
    *,
    session_id: str,
    user_id: int,
    old_refresh_token: str,
    new_refresh_token: str,
) -> UserSession | None:
    session = (
        await db.execute(
            select(UserSession).where(
                UserSession.id == session_id,
                UserSession.user_id == user_id,
                UserSession.revoked_at.is_(None),
                UserSession.refresh_token_hash == hash_refresh_token(old_refresh_token),
            )
        )
    ).scalar_one_or_none()
    if session is None:
        return None
    session.refresh_token_hash = hash_refresh_token(new_refresh_token)
    session.last_seen_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(session)
    return session


async def revoke_user_session(db: AsyncSession, *, session_id: str, user_id: int) -> bool:
    result = await db.execute(
        update(UserSession)
        .where(
            UserSession.id == session_id,
            UserSession.user_id == user_id,
            UserSession.revoked_at.is_(None),
        )
        .values(revoked_at=datetime.now(timezone.utc))
        .execution_options(synchronize_session=False)
    )
    await db.commit()
    return bool(result.rowcount)


async def revoke_other_user_sessions(
    db: AsyncSession,
    *,
    current_session_id: str,
    user_id: int,
) -> int:
    result = await db.execute(
        update(UserSession)
        .where(
            UserSession.user_id == user_id,
            UserSession.id != current_session_id,
            UserSession.revoked_at.is_(None),
        )
        .values(revoked_at=datetime.now(timezone.utc))
        .execution_options(synchronize_session=False)
    )
    await db.commit()
    return int(result.rowcount or 0)
