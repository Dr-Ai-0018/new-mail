from __future__ import annotations

import pytest

from app.routers import auth as auth_router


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
