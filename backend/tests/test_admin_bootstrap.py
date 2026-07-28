from __future__ import annotations

import pytest

from app.models.user import User
from app.security.crypto import encrypt
from app.security.password import hash_password
from app.services.admin_bootstrap import AdminBootstrapError, bootstrap_admin


def _user(username: str, *, active: bool = True) -> User:
    return User(
        username=username,
        email=f"{username}@example.test",
        display_name=username,
        hashed_password=hash_password("StrongPass1"),
        stalwart_username=username,
        encrypted_app_password=encrypt("app-password"),
        settings={},
        is_active=active,
    )


@pytest.mark.asyncio
async def test_bootstrap_admin_promotes_one_verified_existing_user(session_factory):
    async with session_factory() as session:
        target = _user("operator")
        session.add(target)
        await session.commit()

        promoted = await bootstrap_admin(session, "operator")

        assert promoted.is_admin is True


@pytest.mark.asyncio
async def test_bootstrap_admin_rejects_missing_disabled_and_second_admin(session_factory):
    async with session_factory() as session:
        with pytest.raises(AdminBootstrapError, match="does not exist"):
            await bootstrap_admin(session, "missing")
        await session.rollback()

        disabled = _user("disabled", active=False)
        session.add(disabled)
        await session.commit()
        with pytest.raises(AdminBootstrapError, match="disabled"):
            await bootstrap_admin(session, "disabled")
        await session.rollback()

        first = _user("first")
        second = _user("second")
        session.add_all([first, second])
        await session.commit()
        await bootstrap_admin(session, "first")
        with pytest.raises(AdminBootstrapError, match="already exists"):
            await bootstrap_admin(session, "second")
