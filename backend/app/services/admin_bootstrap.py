"""Explicit, operator-only initial administrator bootstrap."""

from __future__ import annotations

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User

ADMIN_BOOTSTRAP_LOCK_ID = 0x4B424D41494C


class AdminBootstrapError(RuntimeError):
    pass


async def bootstrap_admin(db: AsyncSession, username: str) -> User:
    """Promote one verified existing user when no administrator exists."""
    bind = db.get_bind()
    if bind.dialect.name == "postgresql":
        await db.execute(
            text("SELECT pg_advisory_xact_lock(:lock_id)"),
            {"lock_id": ADMIN_BOOTSTRAP_LOCK_ID},
        )

    target = (
        await db.execute(select(User).where(User.username == username).with_for_update())
    ).scalar_one_or_none()
    if target is None:
        raise AdminBootstrapError("target user does not exist")
    if not target.is_active:
        raise AdminBootstrapError("target user is disabled")
    if target.is_admin:
        return target

    admin_count = (
        await db.execute(select(func.count()).select_from(User).where(User.is_admin.is_(True)))
    ).scalar_one()
    if admin_count:
        raise AdminBootstrapError("an administrator already exists")

    target.is_admin = True
    await db.commit()
    await db.refresh(target)
    return target
