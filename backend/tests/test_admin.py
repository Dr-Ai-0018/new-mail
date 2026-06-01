from __future__ import annotations

import pytest
from sqlalchemy import func, select

from app.models.audit_log import AuditLog
from app.models.system_config import SystemConfig


@pytest.mark.asyncio
async def test_admin_routes_forbid_non_admin(authed_client, user):
    response = await authed_client.get("/api/v1/admin/users")
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_admin_user_list_detail_and_search(admin_authed_client, user, admin_user):
    listed = await admin_authed_client.get("/api/v1/admin/users", params={"limit": 10, "offset": 0})
    assert listed.status_code == 200
    payload = listed.json()
    assert payload["total"] == 2
    assert len(payload["users"]) == 2

    searched = await admin_authed_client.get("/api/v1/admin/users", params={"q": "testuser"})
    assert searched.status_code == 200
    assert searched.json()["total"] == 1

    detail = await admin_authed_client.get(f"/api/v1/admin/users/{user.id}")
    assert detail.status_code == 200
    assert detail.json()["user"]["username"] == user.username


@pytest.mark.asyncio
async def test_admin_update_disable_and_self_protection(admin_authed_client, admin_user, user, monkeypatch):
    calls: list[tuple[str, str]] = []

    async def fake_update_display_name(username: str, display_name: str) -> None:
        calls.append((username, display_name))

    monkeypatch.setattr("app.routers.admin.stalwart_admin.update_display_name", fake_update_display_name)
    updated = await admin_authed_client.patch(
        f"/api/v1/admin/users/{user.id}",
        json={"displayName": "Managed User", "isAdmin": True},
    )
    assert updated.status_code == 200
    assert updated.json()["user"]["displayName"] == "Managed User"
    assert updated.json()["user"]["isAdmin"] is True
    assert calls == [("testuser", "Managed User")]

    disabled = await admin_authed_client.request("DELETE", f"/api/v1/admin/users/{user.id}")
    assert disabled.status_code == 200
    assert disabled.json()["user"]["isActive"] is False

    self_disable = await admin_authed_client.patch(
        f"/api/v1/admin/users/{admin_user.id}",
        json={"isActive": False},
    )
    assert self_disable.status_code == 400

    self_demote = await admin_authed_client.patch(
        f"/api/v1/admin/users/{admin_user.id}",
        json={"isAdmin": False},
    )
    assert self_demote.status_code == 400


@pytest.mark.asyncio
async def test_admin_reset_password_and_config_flow(admin_authed_client, client, user, monkeypatch):
    async def fake_reset_app_password(username: str) -> str:
        return "new-app-password"

    monkeypatch.setattr("app.routers.admin.stalwart_admin.reset_app_password", fake_reset_app_password)
    reset = await admin_authed_client.post(f"/api/v1/admin/users/{user.id}/reset-password")
    assert reset.status_code == 200
    temp_password = reset.json()["temporaryPassword"]

    relogin = await client.post("/api/v1/auth/login", json={
        "username": user.username,
        "password": temp_password,
    })
    assert relogin.status_code == 200

    config_before = await admin_authed_client.get("/api/v1/admin/config")
    assert config_before.status_code == 200
    assert config_before.json()["config"]["registration_enabled"]["value"] is True

    config_after = await admin_authed_client.patch("/api/v1/admin/config", json={
        "registrationEnabled": False,
        "defaultQuotaMb": 2048,
        "rateLimitMultiplier": 1.5,
    })
    assert config_after.status_code == 200
    config = config_after.json()["config"]
    assert config["registration_enabled"]["value"] is False
    assert config["default_quota_mb"]["value"] == 2048
    assert config["rate_limit_multiplier"]["value"] == 1.5


@pytest.mark.asyncio
async def test_admin_dashboard_and_audit_logs(admin_authed_client, session_factory, admin_user):
    dashboard = await admin_authed_client.get("/api/v1/admin/dashboard")
    assert dashboard.status_code == 200
    assert dashboard.json()["totalUsers"] >= 1
    assert dashboard.json()["activeUsers"] >= 1

    config_update = await admin_authed_client.patch("/api/v1/admin/config", json={"registrationEnabled": False})
    assert config_update.status_code == 200

    logs = await admin_authed_client.get("/api/v1/admin/audit-logs")
    assert logs.status_code == 200
    assert logs.json()["total"] >= 1

    async with session_factory() as session:
        count = (await session.execute(select(func.count()).select_from(AuditLog))).scalar_one()
        assert count >= 1
