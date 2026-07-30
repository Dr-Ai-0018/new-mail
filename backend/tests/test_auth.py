from __future__ import annotations

import logging

from fastapi import HTTPException
import pytest
from sqlalchemy import select
from starlette.requests import Request

from app.exceptions import StalwartError
from app.models.system_config import SystemConfig
from app.models.user import User
from app.routers import auth as auth_router
from app.schemas.auth import LoginRequest, RefreshRequest, RegisterRequest
from app.security.jwt import create_refresh_token
from app.services import system_config as system_config_service
from app.services.system_config import get_system_config_map


@pytest.mark.asyncio
async def test_registration_rejects_reserved_mailbox_localpart(client, monkeypatch):
    called = False

    async def fake_create_account(username: str, display_name: str) -> str:
        nonlocal called
        called = True
        return "password"

    monkeypatch.setattr(auth_router.stalwart_admin, "create_account", fake_create_account)
    response = await client.post(
        "/api/v1/auth/register",
        json={"username": "postmaster", "password": "StrongPass1", "display_name": "Reserved"},
    )
    assert response.status_code == 422
    assert called is False


@pytest.mark.asyncio
async def test_empty_production_config_rejects_registration_before_stalwart_create(
    client,
    session_factory,
    monkeypatch,
):
    calls: list[str] = []

    async def fake_create_account(username: str, display_name: str) -> str:
        calls.append(username)
        return "generated-app-password"

    monkeypatch.setattr(system_config_service.settings, "kbmail_env", "production")
    monkeypatch.setattr(auth_router.stalwart_admin, "create_account", fake_create_account)

    async with session_factory() as session:
        assert (await get_system_config_map(session))["registration_enabled"] is False

    response = await client.post("/api/v1/auth/register", json={
        "username": "productionclosed",
        "password": "StrongPass1",
        "display_name": "Production Closed",
    })
    assert response.status_code == 403
    assert calls == []


@pytest.mark.asyncio
async def test_production_registration_requires_an_explicit_admin_override(
    client,
    session_factory,
    monkeypatch,
):
    calls: list[str] = []

    async def fake_create_account(username: str, display_name: str) -> str:
        calls.append(username)
        return "generated-app-password"

    monkeypatch.setattr(system_config_service.settings, "kbmail_env", "production")
    monkeypatch.setattr(auth_router.stalwart_admin, "create_account", fake_create_account)
    async with session_factory() as session:
        session.add(SystemConfig(key="registration_enabled", value=True, updated_by=None))
        await session.commit()

    response = await client.post("/api/v1/auth/register", json={
        "username": "productionopen",
        "password": "StrongPass1",
        "display_name": "Production Open",
    })
    assert response.status_code == 201
    assert calls == ["productionopen"]


def make_request(path: str = "/api/v1/auth") -> Request:
    return Request({
        "type": "http",
        "method": "POST",
        "path": path,
        "headers": [],
        "scheme": "http",
        "server": ("testserver", 80),
        "client": ("127.0.0.1", 12345),
    })


@pytest.mark.asyncio
async def test_register_success(client, monkeypatch):
    async def fake_create_account(username: str, display_name: str) -> str:
        assert username == "newuser"
        assert display_name == "New User"
        return "generated-app-password"

    monkeypatch.setattr(auth_router.stalwart_admin, "create_account", fake_create_account)

    response = await client.post("/api/v1/auth/register", json={
        "username": "newuser",
        "password": "StrongPass1",
        "display_name": "New User",
    })

    assert response.status_code == 201
    data = response.json()
    assert data["access_token"]
    assert data["refresh_token"]


@pytest.mark.asyncio
async def test_register_and_login_survive_audit_failures(client, monkeypatch):
    async def fake_create_account(username: str, display_name: str) -> str:
        return "generated-app-password"

    async def fake_safe_log_audit(*args, **kwargs) -> bool:
        return False

    monkeypatch.setattr(auth_router.stalwart_admin, "create_account", fake_create_account)
    monkeypatch.setattr(auth_router, "safe_log_audit", fake_safe_log_audit)

    register = await client.post("/api/v1/auth/register", json={
        "username": "auditfail",
        "password": "StrongPass1",
        "display_name": "Audit Fail",
    })
    assert register.status_code == 201
    assert register.json()["access_token"]

    login = await client.post("/api/v1/auth/login", json={
        "username": "auditfail",
        "password": "StrongPass1",
    })
    assert login.status_code == 200
    assert login.json()["access_token"]


@pytest.mark.asyncio
async def test_register_handles_stalwart_failures(client, monkeypatch, caplog):
    async def fail_with_stalwart(username: str, display_name: str) -> str:
        raise StalwartError("boom")

    async def fail_with_generic(username: str, display_name: str) -> str:
        raise RuntimeError("boom")

    monkeypatch.setattr(auth_router.stalwart_admin, "create_account", fail_with_stalwart)
    with caplog.at_level(logging.ERROR, logger="app.routers.auth"):
        stale = await client.post("/api/v1/auth/register", json={
            "username": "staleuser",
            "password": "StrongPass1",
            "display_name": "Stale User",
        })
    assert stale.status_code == 502
    assert any(
        "auth_register " in record.getMessage()
        and "username=staleuser" in record.getMessage()
        and "failure_stage=stalwart_create_account" in record.getMessage()
        and "failure_type=stalwart_error" in record.getMessage()
        for record in caplog.records
    )

    monkeypatch.setattr(auth_router.stalwart_admin, "create_account", fail_with_generic)
    generic = await client.post("/api/v1/auth/register", json={
        "username": "genericuser",
        "password": "StrongPass1",
        "display_name": "Generic User",
    })
    assert generic.status_code == 500


@pytest.mark.asyncio
async def test_register_duplicate_username(client, user, monkeypatch):
    async def fake_create_account(username: str, display_name: str) -> str:
        return "generated-app-password"

    monkeypatch.setattr(auth_router.stalwart_admin, "create_account", fake_create_account)
    response = await client.post("/api/v1/auth/register", json={
        "username": user.username,
        "password": "StrongPass1",
        "display_name": "Another User",
    })
    assert response.status_code == 400
    assert response.json()["message"] == "Username already taken"


@pytest.mark.asyncio
async def test_register_weak_password_and_invalid_display_name(client):
    weak = await client.post("/api/v1/auth/register", json={
        "username": "weakuser",
        "password": "weakpass",
        "display_name": "Weak User",
    })
    assert weak.status_code == 422

    invalid_name = await client.post("/api/v1/auth/register", json={
        "username": "badname",
        "password": "StrongPass1",
        "display_name": "Bad\nName",
    })
    assert invalid_name.status_code == 422


@pytest.mark.asyncio
async def test_login_success_wrong_password_and_missing_user(client, user):
    success = await client.post("/api/v1/auth/login", json={
        "username": user.username,
        "password": "StrongPass1",
    })
    assert success.status_code == 200
    assert success.json()["access_token"]

    wrong_password = await client.post("/api/v1/auth/login", json={
        "username": user.username,
        "password": "WrongPass1",
    })
    assert wrong_password.status_code == 401

    missing_user = await client.post("/api/v1/auth/login", json={
        "username": "ghost",
        "password": "StrongPass1",
    })
    assert missing_user.status_code == 401


@pytest.mark.asyncio
async def test_login_rejects_disabled_account(client, session_factory, user):
    async with session_factory() as session:
        db_user = await session.get(type(user), user.id)
        db_user.is_active = False
        await session.commit()

    disabled = await client.post("/api/v1/auth/login", json={
        "username": user.username,
        "password": "StrongPass1",
    })
    assert disabled.status_code == 403


@pytest.mark.asyncio
async def test_refresh_success_and_invalid_refresh_token(client, user):
    login = await client.post("/api/v1/auth/login", json={
        "username": user.username,
        "password": "StrongPass1",
    })
    refresh_token = login.json()["refresh_token"]

    refreshed = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token})
    assert refreshed.status_code == 200
    assert refreshed.json()["access_token"]

    invalid = await client.post("/api/v1/auth/refresh", json={"refresh_token": "not-a-token"})
    assert invalid.status_code == 401

    wrong_type = await client.post("/api/v1/auth/refresh", json={"refresh_token": login.json()["access_token"]})
    assert wrong_type.status_code == 401


@pytest.mark.asyncio
async def test_me_authorized_and_unauthorized(client, user):
    login = await client.post("/api/v1/auth/login", json={
        "username": user.username,
        "password": "StrongPass1",
    })
    access_token = login.json()["access_token"]

    me = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access_token}"})
    assert me.status_code == 200
    assert me.json()["username"] == user.username

    unauthorized = await client.get("/api/v1/auth/me")
    assert unauthorized.status_code == 401


@pytest.mark.asyncio
async def test_logout_revokes_refresh_token(client, user):
    login = await client.post("/api/v1/auth/login", json={
        "username": user.username,
        "password": "StrongPass1",
    })
    payload = login.json()

    logout = await client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {payload['access_token']}"},
    )
    assert logout.status_code == 200

    refreshed = await client.post("/api/v1/auth/refresh", json={"refresh_token": payload["refresh_token"]})
    assert refreshed.status_code == 401


@pytest.mark.asyncio
async def test_register_function_rolls_back_and_cleans_up(session_factory, monkeypatch):
    async with session_factory() as session:
        async def fake_create_account(username: str, display_name: str) -> str:
            return "generated-app-password"

        cleanup_calls: list[str] = []

        async def fake_delete_account(username: str) -> None:
            cleanup_calls.append(username)

        async def failing_commit():
            raise RuntimeError("db write failed")

        monkeypatch.setattr(auth_router.stalwart_admin, "create_account", fake_create_account)
        monkeypatch.setattr(auth_router.stalwart_admin, "delete_account", fake_delete_account)
        monkeypatch.setattr(session, "commit", failing_commit)

        with pytest.raises(HTTPException) as exc:
            await auth_router.register(
                RegisterRequest(username="rollback", password="StrongPass1", display_name="Rollback User"),
                request=make_request("/api/v1/auth/register"),
                db=session,
                _=None,
            )
        assert exc.value.status_code == 500
        assert cleanup_calls == ["rollback"]


@pytest.mark.asyncio
async def test_login_and_refresh_functions_cover_remaining_branches(session_factory, user, monkeypatch):
    async with session_factory() as session:
        login_response = await auth_router.login(
            LoginRequest(username=user.username, password="StrongPass1"),
            request=make_request("/api/v1/auth/login"),
            db=session,
            _=None,
        )
        assert login_response.access_token
        assert login_response.refresh_token

        db_user = (await session.execute(select(User).where(User.id == user.id))).scalar_one()
        db_user.is_active = False
        await session.commit()

        with pytest.raises(HTTPException) as disabled:
            await auth_router.login(
                LoginRequest(username=user.username, password="StrongPass1"),
                request=make_request("/api/v1/auth/login"),
                db=session,
                _=None,
            )
        assert disabled.value.status_code == 403

        db_user.is_active = True
        db_user.token_version += 1
        await session.commit()
        revoked_token = create_refresh_token(user.id, token_version=0)

        async def fake_exists_true(user_id, token):
            return True

        monkeypatch.setattr(auth_router, "refresh_token_exists", fake_exists_true)
        with pytest.raises(HTTPException) as revoked:
            await auth_router.refresh(
                RefreshRequest(refresh_token=revoked_token),
                request=make_request("/api/v1/auth/refresh"),
                db=session,
                _=None,
            )
        assert revoked.value.status_code == 401

        fresh_token = create_refresh_token(user.id, token_version=db_user.token_version)
        async def fake_exists_false(user_id, token):
            return False

        monkeypatch.setattr(auth_router, "refresh_token_exists", fake_exists_false)
        with pytest.raises(HTTPException) as missing:
            await auth_router.refresh(
                RefreshRequest(refresh_token=fresh_token),
                request=make_request("/api/v1/auth/refresh"),
                db=session,
                _=None,
            )
        assert missing.value.status_code == 401


@pytest.mark.asyncio
async def test_public_registration_never_bootstraps_admin_and_honors_toggle(session_factory, monkeypatch):
    async with session_factory() as session:
        async def fake_create_account(username: str, display_name: str) -> str:
            return "generated-app-password"

        monkeypatch.setattr(auth_router.stalwart_admin, "create_account", fake_create_account)
        monkeypatch.setattr(auth_router.settings, "admin_username", "firstadmin")
        response = await auth_router.register(
            RegisterRequest(username="firstadmin", password="StrongPass1", display_name="First Admin"),
            request=make_request("/api/v1/auth/register"),
            db=session,
            _=None,
        )
        assert response.access_token

        created = (await session.execute(select(User).where(User.username == "firstadmin"))).scalar_one()
        assert created.is_admin is False

        session.add(SystemConfig(key="registration_enabled", value=False, updated_by=created.id))
        await session.commit()

        with pytest.raises(HTTPException) as disabled:
            await auth_router.register(
                RegisterRequest(username="closed", password="StrongPass1", display_name="Closed User"),
                request=make_request("/api/v1/auth/register"),
                db=session,
                _=None,
            )
        assert disabled.value.status_code == 403


@pytest.mark.asyncio
async def test_registration_token_failure_deletes_local_user_before_stalwart_cleanup(
    session_factory,
    monkeypatch,
):
    async with session_factory() as session:
        cleanup_calls: list[str] = []
        audit_calls: list[str] = []

        async def fake_create_account(username: str, display_name: str) -> str:
            return "generated-app-password"

        async def fake_delete_account(username: str) -> None:
            cleanup_calls.append(username)

        async def fail_store_refresh_token(user_id: int, token: str) -> None:
            raise RuntimeError("redis write failed")

        async def record_audit(*args, **kwargs) -> bool:
            audit_calls.append(kwargs["action"])
            return True

        monkeypatch.setattr(auth_router.stalwart_admin, "create_account", fake_create_account)
        monkeypatch.setattr(auth_router.stalwart_admin, "delete_account", fake_delete_account)
        monkeypatch.setattr(auth_router, "store_refresh_token", fail_store_refresh_token)
        monkeypatch.setattr(auth_router, "safe_log_audit", record_audit)

        with pytest.raises(RuntimeError, match="redis write failed"):
            await auth_router.register(
                RegisterRequest(
                    username="tokenfailure",
                    password="StrongPass1",
                    display_name="Token Failure",
                ),
                request=make_request("/api/v1/auth/register"),
                db=session,
                _=None,
            )

        remaining = (
            await session.execute(select(User).where(User.username == "tokenfailure"))
        ).scalar_one_or_none()
        assert remaining is None
        assert cleanup_calls == ["tokenfailure"]
        assert audit_calls == []
