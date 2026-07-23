"""Real PostgreSQL/Redis checks for account-disable authentication invariants."""

from __future__ import annotations

import asyncio
import os
from datetime import datetime, timezone
from uuid import uuid4

import pytest
import redis.asyncio as redis_async
from fastapi import HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import delete, select
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app import database
from app.deps import get_current_user
from app.exceptions import DevApiError
from app.models.audit_log import AuditLog
from app.models.developer import ApiToken, DeveloperProfile
from app.models.user import User
from app.models.user_session import UserSession
from app.routers import admin as admin_router
from app.routers import auth as auth_router
from app.routers import developer as developer_router
from app.schemas.auth import RefreshRequest
from app.schemas.developer import ApiTokenCreate
from app.security.jwt import create_access_token, create_refresh_token
from app.security.token_store import store_refresh_token
from app.services.admin_bootstrap import AdminBootstrapError, bootstrap_admin
from app.services.dev_auth import get_dev_auth_context, hash_api_token


pytestmark = pytest.mark.integration


def _database_url() -> str:
    value = os.getenv("INTEGRATION_DATABASE_URL")
    if not value:
        pytest.skip("INTEGRATION_DATABASE_URL is not configured")
    database_name = make_url(value).database or ""
    if "test" not in database_name.lower():
        pytest.fail("integration database name must contain 'test'")
    return value


def _redis_url() -> str:
    value = os.getenv("INTEGRATION_REDIS_URL")
    if not value:
        pytest.skip("INTEGRATION_REDIS_URL is not configured")
    return value


def _request(path: str, method: str = "GET", authorization: str | None = None) -> Request:
    headers = []
    if authorization:
        headers.append((b"authorization", authorization.encode("ascii")))
    return Request(
        {
            "type": "http",
            "method": method,
            "path": path,
            "headers": headers,
            "client": ("127.0.0.1", 54321),
        }
    )


async def _create_user(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    suffix: str,
    is_admin: bool = False,
) -> User:
    async with session_factory() as session:
        user = User(
            username=f"integration-{suffix}",
            email=f"integration-{suffix}@example.test",
            display_name=f"Integration {suffix}",
            hashed_password="integration-hash",
            stalwart_username=f"integration-{suffix}",
            encrypted_app_password=b"integration-password",
            is_active=True,
            is_admin=is_admin,
            settings={},
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)
        return user


async def _create_developer_state(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    user_id: int,
    approved_by: int,
    plaintext_token: str,
) -> tuple[int, int]:
    async with session_factory() as session:
        profile = DeveloperProfile(
            user_id=user_id,
            status="active",
            mailbox_quota=5,
            approved_by=approved_by,
            approved_at=datetime.now(timezone.utc),
            note="integration",
        )
        token = ApiToken(
            user_id=user_id,
            name="integration-token",
            token_hash=hash_api_token(plaintext_token),
            prefix=plaintext_token[:12],
            scopes=["mailboxes:read"],
        )
        session.add_all([profile, token])
        await session.commit()
        await session.refresh(profile)
        await session.refresh(token)
        return profile.id, token.id


async def _cleanup_users(
    session_factory: async_sessionmaker[AsyncSession],
    user_ids: list[int],
) -> None:
    async with session_factory() as session:
        await session.execute(delete(AuditLog).where(AuditLog.user_id.in_(user_ids)))
        await session.execute(delete(ApiToken).where(ApiToken.user_id.in_(user_ids)))
        await session.execute(delete(DeveloperProfile).where(DeveloperProfile.user_id.in_(user_ids)))
        await session.execute(delete(UserSession).where(UserSession.user_id.in_(user_ids)))
        await session.execute(delete(User).where(User.id.in_(user_ids)))
        await session.commit()


async def test_disable_invalidates_access_refresh_and_developer_tokens(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine = create_async_engine(_database_url())
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    redis = redis_async.from_url(_redis_url(), decode_responses=True)
    suffix = uuid4().hex[:12]
    user_ids: list[int] = []

    monkeypatch.setattr(database, "async_session", session_factory)
    monkeypatch.setattr("app.security.token_store.get_redis", lambda: redis)

    try:
        admin = await _create_user(session_factory, suffix=f"admin-{suffix}", is_admin=True)
        user = await _create_user(session_factory, suffix=f"user-{suffix}")
        user_ids.extend([admin.id, user.id])

        plaintext_dev_token = "kbm_" + "a" * 40
        profile_id, token_id = await _create_developer_state(
            session_factory,
            user_id=user.id,
            approved_by=admin.id,
            plaintext_token=plaintext_dev_token,
        )

        access_token = create_access_token(user.id, user.username, user.token_version)
        refresh_token = create_refresh_token(user.id, user.token_version)
        await store_refresh_token(user.id, refresh_token)

        async with session_factory() as session:
            active_user = await get_current_user(
                _request("/api/v1/auth/me"),
                HTTPAuthorizationCredentials(scheme="Bearer", credentials=access_token),
                session,
            )
            assert active_user.id == user.id
            dev_context = await get_dev_auth_context(
                _request("/api/dev/v1/mailboxes"),
                HTTPAuthorizationCredentials(scheme="Bearer", credentials=plaintext_dev_token),
                session,
            )
            assert dev_context.user_id == user.id

        async with session_factory() as session:
            db_admin = await session.get(User, admin.id)
            assert db_admin is not None
            response = await admin_router.disable_user(
                user.id,
                _request(f"/api/v1/admin/users/{user.id}", method="DELETE"),
                db_admin,
                session,
                None,
            )
            assert response["user"].is_active is False

        async with session_factory() as session:
            with pytest.raises(HTTPException) as access_error:
                await get_current_user(
                    _request("/api/v1/auth/me"),
                    HTTPAuthorizationCredentials(scheme="Bearer", credentials=access_token),
                    session,
                )
            assert access_error.value.status_code == 401

        async with session_factory() as session:
            with pytest.raises(HTTPException) as refresh_error:
                await auth_router.refresh(
                    RefreshRequest(refresh_token=refresh_token),
                    _request("/api/v1/auth/refresh", method="POST"),
                    session,
                    None,
                )
            assert refresh_error.value.status_code == 401

        async with session_factory() as session:
            with pytest.raises(DevApiError) as dev_error:
                await get_dev_auth_context(
                    _request("/api/dev/v1/mailboxes"),
                    HTTPAuthorizationCredentials(scheme="Bearer", credentials=plaintext_dev_token),
                    session,
                )
            assert dev_error.value.code == "token_revoked"

        async with session_factory() as session:
            db_user = await session.get(User, user.id)
            db_profile = await session.get(DeveloperProfile, profile_id)
            db_token = await session.get(ApiToken, token_id)
            assert db_user is not None and db_user.is_active is False
            assert db_user.token_version == user.token_version + 1
            assert db_profile is not None and db_profile.status == "suspended"
            assert db_token is not None and db_token.revoked_at is not None

        refresh_keys = [key async for key in redis.scan_iter(match=f"refresh:{user.id}:*")]
        assert refresh_keys == []
    finally:
        if user_ids:
            await _cleanup_users(session_factory, user_ids)
        await redis.aclose()
        await engine.dispose()


async def test_token_creation_race_with_disable_has_no_active_token_survivor(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine = create_async_engine(_database_url())
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    redis = redis_async.from_url(_redis_url(), decode_responses=True)
    suffix = uuid4().hex[:12]
    user_ids: list[int] = []

    monkeypatch.setattr(database, "async_session", session_factory)
    monkeypatch.setattr("app.security.token_store.get_redis", lambda: redis)

    try:
        admin = await _create_user(session_factory, suffix=f"race-admin-{suffix}", is_admin=True)
        user_ids.append(admin.id)

        for index in range(10):
            user = await _create_user(session_factory, suffix=f"race-{suffix}-{index}")
            user_ids.append(user.id)
            await _create_developer_state(
                session_factory,
                user_id=user.id,
                approved_by=admin.id,
                plaintext_token="kbm_" + f"{index:040d}",
            )

            async with session_factory() as create_session, session_factory() as disable_session:
                create_user = await create_session.get(User, user.id)
                disable_admin = await disable_session.get(User, admin.id)
                assert create_user is not None and disable_admin is not None

                create_result, disable_result = await asyncio.gather(
                    developer_router.create_api_token(
                        ApiTokenCreate(name=f"race-{index}", scopes=["mailboxes:read"]),
                        _request("/api/v1/dev/tokens", method="POST"),
                        create_user,
                        create_session,
                        None,
                    ),
                    admin_router.disable_user(
                        user.id,
                        _request(f"/api/v1/admin/users/{user.id}", method="DELETE"),
                        disable_admin,
                        disable_session,
                        None,
                    ),
                    return_exceptions=True,
                )

            assert not isinstance(disable_result, Exception)
            if isinstance(create_result, Exception):
                assert isinstance(create_result, HTTPException)
                assert create_result.status_code == 403

            async with session_factory() as session:
                db_user = await session.get(User, user.id)
                profile = (
                    await session.execute(
                        select(DeveloperProfile).where(DeveloperProfile.user_id == user.id)
                    )
                ).scalar_one()
                active_token_count = len(
                    (
                        await session.execute(
                            select(ApiToken).where(
                                ApiToken.user_id == user.id,
                                ApiToken.revoked_at.is_(None),
                            )
                        )
                    ).scalars().all()
                )
                assert db_user is not None and db_user.is_active is False
                assert profile.status == "suspended"
                assert active_token_count == 0
    finally:
        if user_ids:
            await _cleanup_users(session_factory, user_ids)
        await redis.aclose()
        await engine.dispose()


async def test_admin_bootstrap_allows_exactly_one_winner_on_postgresql() -> None:
    engine = create_async_engine(_database_url())
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    suffix = uuid4().hex[:12]
    user_ids: list[int] = []

    async def promote(username: str) -> User | Exception:
        async with session_factory() as session:
            try:
                return await bootstrap_admin(session, username)
            except Exception as exc:
                await session.rollback()
                return exc

    try:
        async with session_factory() as session:
            existing_admin = (
                await session.execute(select(User.id).where(User.is_admin.is_(True)).limit(1))
            ).scalar_one_or_none()
        if existing_admin is not None:
            pytest.fail("integration database contains an unexpected administrator")

        first = await _create_user(session_factory, suffix=f"bootstrap-a-{suffix}")
        second = await _create_user(session_factory, suffix=f"bootstrap-b-{suffix}")
        user_ids.extend([first.id, second.id])

        results = await asyncio.gather(
            promote(first.username),
            promote(second.username),
        )

        winners = [result for result in results if isinstance(result, User)]
        losers = [result for result in results if isinstance(result, Exception)]
        assert len(winners) == 1
        assert len(losers) == 1
        assert isinstance(losers[0], AdminBootstrapError)
        assert str(losers[0]) == "an administrator already exists"

        async with session_factory() as session:
            promoted_users = (
                await session.execute(
                    select(User).where(
                        User.id.in_(user_ids),
                        User.is_admin.is_(True),
                    )
                )
            ).scalars().all()
        assert len(promoted_users) == 1
        assert promoted_users[0].id == winners[0].id
    finally:
        if user_ids:
            await _cleanup_users(session_factory, user_ids)
        await engine.dispose()
