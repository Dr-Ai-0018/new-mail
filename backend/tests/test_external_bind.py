from __future__ import annotations

import pytest

from app.models.user import CREDENTIAL_SOURCE_EXTERNAL_BIND, User
from app.routers import admin as admin_router
from app.routers import users as users_router


async def _mark_external_bind(session_factory, user_id: int) -> bytes:
    async with session_factory() as session:
        user = await session.get(User, user_id)
        assert user is not None
        user.credential_source = CREDENTIAL_SOURCE_EXTERNAL_BIND
        encrypted_app_password = user.encrypted_app_password
        await session.commit()
        return encrypted_app_password


@pytest.mark.asyncio
async def test_external_bind_profile_updates_locally_without_stalwart_write(
    authed_client,
    session_factory,
    user,
    monkeypatch,
):
    calls: list[tuple[str, str]] = []

    async def fake_update_display_name(username: str, display_name: str) -> None:
        calls.append((username, display_name))

    await _mark_external_bind(session_factory, user.id)
    monkeypatch.setattr(users_router.stalwart_admin, "update_display_name", fake_update_display_name)

    response = await authed_client.patch("/api/v1/users/profile", json={"displayName": "Local Only"})

    assert response.status_code == 200
    assert response.json()["user"]["displayName"] == "Local Only"
    assert calls == []


@pytest.mark.asyncio
async def test_external_bind_password_change_preserves_jmap_credential_and_skips_stalwart(
    authed_client,
    client,
    session_factory,
    user,
    monkeypatch,
):
    calls: list[tuple[str, str]] = []

    async def fake_set_app_password(username: str, app_password: str) -> None:
        calls.append((username, app_password))

    encrypted_app_password = await _mark_external_bind(session_factory, user.id)
    monkeypatch.setattr(users_router.stalwart_admin, "set_app_password", fake_set_app_password)

    response = await authed_client.post("/api/v1/users/change-password", json={
        "oldPassword": "StrongPass1",
        "newPassword": "LocalOnlyPass1",
    })
    assert response.status_code == 200
    assert calls == []

    async with session_factory() as session:
        updated = await session.get(User, user.id)
        assert updated is not None
        assert updated.encrypted_app_password == encrypted_app_password

    login = await client.post("/api/v1/auth/login", json={
        "username": user.username,
        "password": "LocalOnlyPass1",
    })
    assert login.status_code == 200


@pytest.mark.asyncio
async def test_external_bind_self_delete_suspends_locally_without_stalwart_delete(
    authed_client,
    session_factory,
    user,
    monkeypatch,
):
    calls: list[str] = []

    async def fake_delete_account(username: str) -> None:
        calls.append(username)

    await _mark_external_bind(session_factory, user.id)
    monkeypatch.setattr(users_router.stalwart_admin, "delete_account", fake_delete_account)

    response = await authed_client.request(
        "DELETE",
        "/api/v1/users/account",
        json={"password": "StrongPass1"},
    )

    assert response.status_code == 200
    assert calls == []
    async with session_factory() as session:
        suspended = await session.get(User, user.id)
        assert suspended is not None and suspended.is_active is False


@pytest.mark.asyncio
async def test_external_bind_admin_reset_is_local_only(
    admin_authed_client,
    client,
    session_factory,
    user,
    monkeypatch,
):
    calls: list[tuple[str, str]] = []

    async def fake_set_app_password(username: str, app_password: str) -> None:
        calls.append((username, app_password))

    encrypted_app_password = await _mark_external_bind(session_factory, user.id)
    monkeypatch.setattr(admin_router.stalwart_admin, "set_app_password", fake_set_app_password)

    response = await admin_authed_client.post(f"/api/v1/admin/users/{user.id}/reset-password")

    assert response.status_code == 200
    assert calls == []
    async with session_factory() as session:
        updated = await session.get(User, user.id)
        assert updated is not None
        assert updated.encrypted_app_password == encrypted_app_password

    login = await client.post("/api/v1/auth/login", json={
        "username": user.username,
        "password": response.json()["temporaryPassword"],
    })
    assert login.status_code == 200


@pytest.mark.asyncio
async def test_external_bind_admin_display_name_update_is_local_only(
    admin_authed_client,
    session_factory,
    user,
    monkeypatch,
):
    calls: list[tuple[str, str]] = []

    async def fake_update_display_name(username: str, display_name: str) -> None:
        calls.append((username, display_name))

    await _mark_external_bind(session_factory, user.id)
    monkeypatch.setattr(admin_router.stalwart_admin, "update_display_name", fake_update_display_name)

    response = await admin_authed_client.patch(
        f"/api/v1/admin/users/{user.id}",
        json={"displayName": "Admin Local Only"},
    )

    assert response.status_code == 200
    assert response.json()["user"]["displayName"] == "Admin Local Only"
    assert calls == []
