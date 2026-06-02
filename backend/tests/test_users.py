from __future__ import annotations

import pytest

from app.routers import users as users_router


@pytest.mark.asyncio
async def test_get_and_patch_user_settings(authed_client):
    initial = await authed_client.get("/api/v1/users/settings")
    assert initial.status_code == 200
    assert initial.json()["settings"]["emailsPerPage"] == 50
    assert initial.json()["settings"]["signatureEnabled"] is False

    updated = await authed_client.patch("/api/v1/users/settings", json={
        "language": "en-US",
        "timezone": "UTC",
        "emailsPerPage": 25,
        "signatureEnabled": True,
        "textSignature": "Best regards",
        "htmlSignature": '<p>Hello <strong>Team</strong><script>alert(1)</script><img src="https://safe.test/a.png" onerror="alert(2)"><a href="javascript:alert(3)" target="_blank">bad</a><a href="https://safe.test" target="_blank" rel="noopener">ok</a></p>',
    })
    assert updated.status_code == 200
    data = updated.json()["settings"]
    assert data["language"] == "en-US"
    assert data["timezone"] == "UTC"
    assert data["emailsPerPage"] == 25
    assert data["signatureEnabled"] is True
    assert data["textSignature"] == "Best regards"
    assert data["htmlSignature"] == '<p>Hello <strong>Team</strong><img src="https://safe.test/a.png"><a target="_blank">bad</a><a href="https://safe.test" target="_blank" rel="noopener">ok</a></p>'

    fetched_again = await authed_client.get("/api/v1/users/settings")
    assert fetched_again.status_code == 200
    assert fetched_again.json()["settings"]["signatureEnabled"] is True
    assert fetched_again.json()["settings"]["htmlSignature"] == data["htmlSignature"]


@pytest.mark.asyncio
async def test_patch_profile_updates_display_name(authed_client, monkeypatch):
    calls: list[tuple[str, str]] = []

    async def fake_update_display_name(username: str, display_name: str) -> None:
        calls.append((username, display_name))

    monkeypatch.setattr(users_router.stalwart_admin, "update_display_name", fake_update_display_name)
    response = await authed_client.patch("/api/v1/users/profile", json={"displayName": "Renamed User"})
    assert response.status_code == 200
    assert response.json()["user"]["displayName"] == "Renamed User"
    assert calls == [("testuser", "Renamed User")]


@pytest.mark.asyncio
async def test_change_password_success_invalidates_old_token_and_old_password(authed_client, client, user, monkeypatch):
    async def fake_reset_app_password(username: str) -> str:
        return "new-app-password"

    monkeypatch.setattr(users_router.stalwart_admin, "reset_app_password", fake_reset_app_password)
    response = await authed_client.post("/api/v1/users/change-password", json={
        "oldPassword": "StrongPass1",
        "newPassword": "NewStrongPass1",
    })
    assert response.status_code == 200

    old_me = await authed_client.get("/api/v1/auth/me")
    assert old_me.status_code == 401

    old_login = await client.post("/api/v1/auth/login", json={
        "username": user.username,
        "password": "StrongPass1",
    })
    assert old_login.status_code == 401

    new_login = await client.post("/api/v1/auth/login", json={
        "username": user.username,
        "password": "NewStrongPass1",
    })
    assert new_login.status_code == 200


@pytest.mark.asyncio
async def test_change_password_rejects_wrong_old_password(authed_client, monkeypatch):
    async def fake_reset_app_password(username: str) -> str:
        return "unused"

    monkeypatch.setattr(users_router.stalwart_admin, "reset_app_password", fake_reset_app_password)
    response = await authed_client.post("/api/v1/users/change-password", json={
        "oldPassword": "WrongPass1",
        "newPassword": "NewStrongPass1",
    })
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_delete_account_disables_login(authed_client, client, user, monkeypatch):
    deleted_users: list[str] = []

    async def fake_delete_account(username: str) -> None:
        deleted_users.append(username)

    monkeypatch.setattr(users_router.stalwart_admin, "delete_account", fake_delete_account)
    response = await authed_client.request("DELETE", "/api/v1/users/account", json={"password": "StrongPass1"})
    assert response.status_code == 200
    assert deleted_users == ["testuser"]

    me_after_delete = await authed_client.get("/api/v1/auth/me")
    assert me_after_delete.status_code == 401

    login = await client.post("/api/v1/auth/login", json={
        "username": user.username,
        "password": "StrongPass1",
    })
    assert login.status_code == 403
