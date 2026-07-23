"""Explicit live checks for Stalwart account lifecycle and compensation."""

from __future__ import annotations

import asyncio
import os
from uuid import uuid4

import httpx
import pytest
from fastapi import HTTPException, Request
from sqlalchemy import delete, select
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import settings
from app.exceptions import JMAPError
from app.models.user import User
from app.routers import auth as auth_router
from app.schemas.auth import RegisterRequest
from app.security.crypto import encrypt
from app.security.password import hash_password
from app.services.jmap_client import JMAPClient
from app.services.stalwart_admin import stalwart_admin


pytestmark = [
    pytest.mark.integration,
    pytest.mark.stalwart,
    pytest.mark.skipif(
        os.getenv("RUN_STALWART_INTEGRATION") != "1",
        reason="set RUN_STALWART_INTEGRATION=1 via the dedicated runner",
    ),
]


def _request() -> Request:
    return Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/api/v1/auth/register",
            "headers": [],
            "client": ("127.0.0.1", 54321),
        }
    )


def _database_url() -> str:
    value = os.getenv("INTEGRATION_DATABASE_URL")
    if not value:
        pytest.fail("INTEGRATION_DATABASE_URL is not configured")
    database_name = make_url(value).database or ""
    if "test" not in database_name.lower():
        pytest.fail("integration database name must contain 'test'")
    return value


async def _wait_until_account_absent(username: str) -> None:
    for _ in range(10):
        if await stalwart_admin.get_account(username) is None:
            return
        await asyncio.sleep(0.2)
    pytest.fail("temporary Stalwart account still exists after cleanup")


async def test_stalwart_account_lifecycle_and_jmap_auth_boundary(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    username = f"kbmail-e2e-{uuid4().hex[:10]}"
    created = False
    monkeypatch.setattr("app.services.jmap_client.get_redis", lambda: None)

    try:
        app_password = await stalwart_admin.create_account(username, "KB Mail E2E")
        created = True

        account = await stalwart_admin.get_account(username)
        assert account is not None

        async with httpx.AsyncClient(timeout=30.0) as http_client:
            client = JMAPClient(username, app_password, http_client)
            mailboxes = await client.get_mailboxes()
            assert mailboxes
            assert any(mailbox.get("role") == "inbox" for mailbox in mailboxes)

        async with httpx.AsyncClient(timeout=30.0) as http_client:
            invalid_client = JMAPClient(username, "invalid-app-password", http_client)
            with pytest.raises(JMAPError) as invalid_auth:
                await invalid_client.get_mailboxes()
            assert (invalid_auth.value.detail or {}).get("upstream_status") in {401, 403}
    finally:
        if created:
            await stalwart_admin.delete_account(username)
            await _wait_until_account_absent(username)


async def test_registration_db_failure_removes_stalwart_account() -> None:
    engine = create_async_engine(_database_url())
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    suffix = uuid4().hex[:10]
    username = f"kbmail-reg-{suffix}"
    collision_username = f"local-{suffix}"
    collision_id: int | None = None

    try:
        async with session_factory() as session:
            collision = User(
                username=collision_username,
                email=f"{username}@{settings.mail_domain}",
                display_name="Registration collision",
                hashed_password=hash_password("StrongPass1"),
                stalwart_username=collision_username,
                encrypted_app_password=encrypt("integration-placeholder"),
                settings={},
            )
            session.add(collision)
            await session.commit()
            await session.refresh(collision)
            collision_id = collision.id

        async with session_factory() as session:
            with pytest.raises(HTTPException) as failed:
                await auth_router.register(
                    RegisterRequest(
                        username=username,
                        password="StrongPass1",
                        display_name="Registration compensation",
                    ),
                    request=_request(),
                    db=session,
                    _=None,
                )
            assert failed.value.status_code == 500

        await _wait_until_account_absent(username)
        async with session_factory() as session:
            local_account = (
                await session.execute(select(User).where(User.username == username))
            ).scalar_one_or_none()
        assert local_account is None
    finally:
        try:
            account = await stalwart_admin.get_account(username)
            if account is not None:
                await stalwart_admin.delete_account(username)
                await _wait_until_account_absent(username)
        finally:
            if collision_id is not None:
                async with session_factory() as session:
                    await session.execute(delete(User).where(User.id == collision_id))
                    await session.commit()
            await engine.dispose()
