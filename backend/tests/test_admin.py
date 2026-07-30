from __future__ import annotations

import pytest
from sqlalchemy import func, select
from starlette.status import HTTP_429_TOO_MANY_REQUESTS

from app.models.audit_log import AuditLog
from app.models.developer import ApiToken, DeveloperProfile, ManagedMailbox
from app.services import system_config as system_config_service
from app.services.system_config import clear_system_config_cache, get_rate_limit_multiplier


@pytest.mark.asyncio
async def test_admin_routes_forbid_non_admin(authed_client, user):
    response = await authed_client.get("/api/v1/admin/users")
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_admin_config_reports_closed_registration_for_empty_production_config(
    admin_authed_client,
    monkeypatch,
):
    monkeypatch.setattr(system_config_service.settings, "kbmail_env", "production")

    response = await admin_authed_client.get("/api/v1/admin/config")

    assert response.status_code == 200
    assert response.json()["config"]["registration_enabled"]["value"] is False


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
async def test_admin_disable_suspends_developer_resources(
    admin_authed_client,
    admin_user,
    user,
    session_factory,
):
    async with session_factory() as session:
        profile = DeveloperProfile(
            user_id=user.id,
            status="active",
            mailbox_quota=5,
            approved_by=admin_user.id,
        )
        token = ApiToken(
            user_id=user.id,
            name="admin-disable",
            token_hash="d" * 64,
            prefix="kbm_admin",
            scopes=["mailboxes:read"],
        )
        mailbox = ManagedMailbox(
            owner_user_id=user.id,
            address="disabled-dev@example.test",
            stalwart_username="disabled-dev",
            encrypted_app_password=b"encrypted",
            label="Disabled developer mailbox",
            status="active",
            created_via="api",
        )
        session.add_all([profile, token, mailbox])
        await session.commit()
        await session.refresh(profile)
        await session.refresh(token)
        await session.refresh(mailbox)
        profile_id, token_id, mailbox_id = profile.id, token.id, mailbox.id

    disabled = await admin_authed_client.request("DELETE", f"/api/v1/admin/users/{user.id}")
    assert disabled.status_code == 200

    async with session_factory() as session:
        profile = await session.get(DeveloperProfile, profile_id)
        token = await session.get(ApiToken, token_id)
        mailbox = await session.get(ManagedMailbox, mailbox_id)
        assert profile is not None and profile.status == "suspended"
        assert token is not None and token.revoked_at is not None
        assert mailbox is not None and mailbox.status == "suspended"


@pytest.mark.asyncio
async def test_admin_reset_password_and_config_flow(admin_authed_client, client, user, monkeypatch):
    calls: list[tuple[str, str]] = []

    async def fake_set_app_password(username: str, mailbox_password: str) -> None:
        calls.append((username, mailbox_password))

    monkeypatch.setattr("app.routers.admin.stalwart_admin.set_app_password", fake_set_app_password)
    reset = await admin_authed_client.post(f"/api/v1/admin/users/{user.id}/reset-password")
    assert reset.status_code == 200
    temp_password = reset.json()["temporaryPassword"]
    assert calls
    assert calls[0][0] == "testuser"
    assert calls[0][1]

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
        "rateLimitMultiplier": 1.5,
    })
    assert config_after.status_code == 200
    config = config_after.json()["config"]
    assert config["registration_enabled"]["value"] is False
    assert config["rate_limit_multiplier"]["value"] == 1.5
    assert "default_quota_mb" not in config

    rejected = await admin_authed_client.patch("/api/v1/admin/config", json={"defaultQuotaMb": 2048})
    assert rejected.status_code == 422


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


@pytest.mark.asyncio
async def test_rate_limit_multiplier_takes_effect(client, admin_access_token):
    clear_system_config_cache()

    updated = await client.patch(
        "/api/v1/admin/config",
        json={"rateLimitMultiplier": 2.0},
        headers={"Authorization": f"Bearer {admin_access_token}"},
    )
    assert updated.status_code == 200

    statuses: list[int] = []
    for _ in range(10):
        response = await client.post(
            "/api/v1/auth/login",
            json={"username": "ghost", "password": "StrongPass1"},
        )
        statuses.append(response.status_code)

    blocked = await client.post(
        "/api/v1/auth/login",
        json={"username": "ghost", "password": "StrongPass1"},
    )
    assert statuses == [401] * 10
    assert blocked.status_code == HTTP_429_TOO_MANY_REQUESTS


@pytest.mark.asyncio
async def test_rate_limit_multiplier_falls_back_to_database_when_caches_miss(
    client,
    admin_access_token,
    fake_redis,
    session_factory,
    monkeypatch,
):
    updated = await client.patch(
        "/api/v1/admin/config",
        json={"rateLimitMultiplier": 2.5},
        headers={"Authorization": f"Bearer {admin_access_token}"},
    )
    assert updated.status_code == 200

    clear_system_config_cache()
    await fake_redis.delete("system_config:rate_limit_multiplier")

    multiplier = await get_rate_limit_multiplier()
    assert multiplier == 2.5

    cached = await fake_redis.get("system_config:rate_limit_multiplier")
    assert cached == "2.5"
