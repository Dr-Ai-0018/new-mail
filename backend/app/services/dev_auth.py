"""API-token authentication for /api/dev/v1."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.exceptions import DevApiError
from app.models.developer import ApiToken, DeveloperProfile
from app.models.user import User

dev_bearer = HTTPBearer(auto_error=False)
LAST_USED_WRITE_INTERVAL = timedelta(minutes=1)


@dataclass(frozen=True)
class DevAuthContext:
    token_id: int
    user_id: int
    profile_id: int
    scopes: frozenset[str]
    token_prefix: str


def hash_api_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


async def get_dev_auth_context(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(dev_bearer),
    db: AsyncSession = Depends(get_db),
) -> DevAuthContext:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise DevApiError("unauthorized", "Missing Bearer API token")
    plaintext = credentials.credentials
    if not plaintext.startswith("kbm_") or len(plaintext) != 44:
        raise DevApiError("unauthorized", "Invalid API token")

    token_row = (
        await db.execute(
            select(ApiToken, User)
            .join(User, User.id == ApiToken.user_id)
            .where(ApiToken.token_hash == hash_api_token(plaintext))
        )
    ).one_or_none()
    if token_row is None:
        raise DevApiError("unauthorized", "Invalid API token")
    token, user = token_row
    if token.revoked_at is not None:
        raise DevApiError("token_revoked", "API token has been revoked")
    if not user.is_active:
        raise DevApiError("unauthorized", "Developer account is not active")

    now = datetime.now(timezone.utc)
    expires_at = token.expires_at
    if expires_at is not None:
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at <= now:
            raise DevApiError("unauthorized", "API token has expired")

    profile = (
        await db.execute(select(DeveloperProfile).where(DeveloperProfile.user_id == token.user_id))
    ).scalar_one_or_none()
    if profile is None or profile.status != "active":
        raise DevApiError("unauthorized", "Developer profile is not active")

    cutoff = now - LAST_USED_WRITE_INTERVAL
    await db.execute(
        update(ApiToken)
        .where(
            ApiToken.id == token.id,
            or_(ApiToken.last_used_at.is_(None), ApiToken.last_used_at < cutoff),
        )
        .values(last_used_at=now)
        .execution_options(synchronize_session=False)
    )
    await db.commit()

    context = DevAuthContext(
        token_id=token.id,
        user_id=token.user_id,
        profile_id=profile.id,
        scopes=frozenset(token.scopes or []),
        token_prefix=token.prefix,
    )
    request.state.dev_auth = context
    return context


def require_dev_scope(scope: str):
    async def dependency(context: DevAuthContext = Depends(get_dev_auth_context)) -> DevAuthContext:
        if scope not in context.scopes:
            raise DevApiError("scope_missing", f"Required scope: {scope}", status_code=403)
        return context

    return dependency
