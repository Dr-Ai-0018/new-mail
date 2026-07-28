from __future__ import annotations

import pytest
from sqlalchemy import select

from app.exceptions import StalwartError
from app.models.audit_log import AuditLog
from app.models.developer import ApiToken, DeveloperProfile, ManagedMailbox
from app.security.crypto import encrypt
from app.services.dev_auth import hash_api_token
from app.routers import users as users_router


@pytest.mark.asyncio
async def test_get_and_patch_user_settings(authed_client):
    initial = await authed_client.get("/api/v1/users/settings")
    assert initial.status_code == 200
    assert initial.json()["settings"]["emailsPerPage"] == 50
    assert initial.json()["settings"]["signatureEnabled"] is False
    assert initial.json()["settings"]["theme"] == "system"
    assert initial.json()["settings"]["navMode"] == "dock"
    assert initial.json()["settings"]["quietHoursStart"] is None
    assert initial.json()["settings"]["quietHoursEnd"] is None

    updated = await authed_client.patch("/api/v1/users/settings", json={
        "language": "en-US",
        "timezone": "UTC",
        "emailsPerPage": 25,
        "signatureEnabled": True,
        "textSignature": "Best regards",
        "htmlSignature": '<p>Hello <strong>Team</strong><script>alert(1)</script><img src="https://safe.test/a.png" onerror="alert(2)"><a href="javascript:alert(3)" target="_blank">bad</a><a href="https://safe.test" target="_blank" rel="noopener">ok</a></p>',
        "theme": "dark",
        "navMode": "sidebar",
        "density": "compact",
        "accentColor": "#112233",
        "reduceMotion": True,
        "dateFormat": "iso",
        "firstDayOfWeek": 0,
        "threadingEnabled": False,
        "markReadDelayMs": 0,
        "sendDelaySeconds": 10,
        "shortcutsEnabled": False,
        "signatureOnReply": False,
        "defaultComposeFormat": "plain",
        "quoteStyle": "collapsed",
        "desktopNotifyEnabled": True,
        "notifySoundEnabled": False,
        "quietHoursStart": "23:00",
        "quietHoursEnd": "07:00",
        "remoteImages": "never",
        "sessionTimeoutMinutes": 30,
    })
    assert updated.status_code == 200
    data = updated.json()["settings"]
    assert data["language"] == "en-US"
    assert data["timezone"] == "UTC"
    assert data["emailsPerPage"] == 25
    assert data["signatureEnabled"] is True
    assert data["textSignature"] == "Best regards"
    assert data["htmlSignature"] == '<p>Hello <strong>Team</strong><img src="https://safe.test/a.png"><a target="_blank">bad</a><a href="https://safe.test" target="_blank" rel="noopener">ok</a></p>'
    assert data["theme"] == "dark"
    assert data["navMode"] == "sidebar"
    assert data["density"] == "compact"
    assert data["accentColor"] == "#112233"
    assert data["reduceMotion"] is True
    assert data["dateFormat"] == "iso"
    assert data["firstDayOfWeek"] == 0
    assert data["threadingEnabled"] is False
    assert data["markReadDelayMs"] == 0
    assert data["sendDelaySeconds"] == 10
    assert data["shortcutsEnabled"] is False
    assert data["signatureOnReply"] is False
    assert data["defaultComposeFormat"] == "plain"
    assert data["quoteStyle"] == "collapsed"
    assert data["desktopNotifyEnabled"] is True
    assert data["notifySoundEnabled"] is False
    assert data["quietHoursStart"] == "23:00"
    assert data["quietHoursEnd"] == "07:00"
    assert data["remoteImages"] == "never"
    assert data["sessionTimeoutMinutes"] == 30

    fetched_again = await authed_client.get("/api/v1/users/settings")
    assert fetched_again.status_code == 200
    assert fetched_again.json()["settings"]["signatureEnabled"] is True
    assert fetched_again.json()["settings"]["htmlSignature"] == data["htmlSignature"]
    assert fetched_again.json()["settings"]["accentColor"] == "#112233"
    assert fetched_again.json()["settings"]["quietHoursStart"] == "23:00"


@pytest.mark.asyncio
async def test_patch_user_settings_partial_update_preserves_other_keys(authed_client):
    seeded = await authed_client.patch("/api/v1/users/settings", json={
        "theme": "dark",
        "accentColor": "#112233",
        "quietHoursStart": "22:00",
        "quietHoursEnd": "06:30",
    })
    assert seeded.status_code == 200

    updated = await authed_client.patch("/api/v1/users/settings", json={"navMode": "sidebar"})
    assert updated.status_code == 200
    data = updated.json()["settings"]
    assert data["theme"] == "dark"
    assert data["navMode"] == "sidebar"
    assert data["accentColor"] == "#112233"
    assert data["quietHoursStart"] == "22:00"
    assert data["quietHoursEnd"] == "06:30"


@pytest.mark.asyncio
async def test_patch_user_settings_allows_explicit_null_resets(authed_client):
    seeded = await authed_client.patch("/api/v1/users/settings", json={
        "accentColor": "#112233",
        "quietHoursStart": "22:00",
        "quietHoursEnd": "06:30",
    })
    assert seeded.status_code == 200

    updated = await authed_client.patch("/api/v1/users/settings", json={
        "accentColor": None,
        "quietHoursStart": None,
        "quietHoursEnd": None,
    })
    assert updated.status_code == 200
    data = updated.json()["settings"]
    assert data["accentColor"] is None
    assert data["quietHoursStart"] is None
    assert data["quietHoursEnd"] is None


@pytest.mark.asyncio
async def test_patch_user_settings_rejects_invalid_accent_color(authed_client):
    response = await authed_client.patch("/api/v1/users/settings", json={"accentColor": "#12345"})
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_patch_user_settings_rejects_invalid_enum(authed_client):
    response = await authed_client.patch("/api/v1/users/settings", json={"theme": "midnight"})
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_patch_user_settings_rejects_half_quiet_hours(authed_client):
    response = await authed_client.patch("/api/v1/users/settings", json={"quietHoursStart": "22:00"})
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_reset_user_settings_restores_defaults(authed_client):
    seeded = await authed_client.patch("/api/v1/users/settings", json={
        "theme": "dark",
        "navMode": "sidebar",
        "accentColor": "#112233",
        "signatureEnabled": True,
        "quietHoursStart": "22:00",
        "quietHoursEnd": "06:30",
    })
    assert seeded.status_code == 200

    reset = await authed_client.post("/api/v1/users/settings/reset")
    assert reset.status_code == 200
    data = reset.json()["settings"]
    assert data["theme"] == "system"
    assert data["navMode"] == "dock"
    assert data["accentColor"] is None
    assert data["signatureEnabled"] is False
    assert data["quietHoursStart"] is None
    assert data["quietHoursEnd"] is None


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
    calls: list[tuple[str, str]] = []

    async def fake_set_app_password(username: str, mailbox_password: str) -> None:
        calls.append((username, mailbox_password))

    monkeypatch.setattr(users_router.stalwart_admin, "set_app_password", fake_set_app_password)
    response = await authed_client.post("/api/v1/users/change-password", json={
        "oldPassword": "StrongPass1",
        "newPassword": "NewStrongPass1",
    })
    assert response.status_code == 200
    assert calls
    assert calls[0][0] == "testuser"
    assert calls[0][1]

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
    async def fake_set_app_password(username: str, mailbox_password: str) -> None:
        raise AssertionError("should not be called")

    monkeypatch.setattr(users_router.stalwart_admin, "set_app_password", fake_set_app_password)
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


async def _seed_developer_resources(session_factory, user, admin_user, token_plaintext: str):
    async with session_factory() as session:
        profile = DeveloperProfile(
            user_id=user.id,
            status="active",
            mailbox_quota=3,
            approved_by=admin_user.id,
            note="S17.3 cleanup",
        )
        token = ApiToken(
            user_id=user.id,
            name="S17.3",
            token_hash=hash_api_token(token_plaintext),
            prefix=token_plaintext[:12],
            scopes=["mailboxes:read"],
        )
        mailbox = ManagedMailbox(
            owner_user_id=user.id,
            address="cleanup@example.test",
            stalwart_username="cleanup",
            encrypted_app_password=encrypt("secret"),
            label="Cleanup",
            status="active",
            created_via="dev_api",
        )
        session.add_all([profile, token, mailbox])
        await session.commit()
        await session.refresh(profile)
        await session.refresh(token)
        await session.refresh(mailbox)
        return profile.id, token.id, mailbox.id


@pytest.mark.asyncio
async def test_delete_account_suspends_developer_resources_and_revokes_tokens(
    client,
    access_token,
    admin_access_token,
    user,
    admin_user,
    session_factory,
    monkeypatch,
):
    token_plaintext = "kbm_" + "a" * 40
    profile_id, token_id, mailbox_id = await _seed_developer_resources(
        session_factory,
        user,
        admin_user,
        token_plaintext,
    )

    async def fake_delete_account(username: str) -> None:
        assert username == user.stalwart_username

    monkeypatch.setattr(users_router.stalwart_admin, "delete_account", fake_delete_account)
    deleted = await client.request(
        "DELETE",
        "/api/v1/users/account",
        headers={"Authorization": f"Bearer {access_token}"},
        json={"password": "StrongPass1"},
    )
    assert deleted.status_code == 200

    rejected = await client.get(
        "/api/dev/v1/ping",
        headers={"Authorization": f"Bearer {token_plaintext}"},
    )
    assert rejected.status_code == 401
    assert rejected.json()["error"]["code"] == "token_revoked"

    async with session_factory() as session:
        profile = await session.get(DeveloperProfile, profile_id)
        token = await session.get(ApiToken, token_id)
        mailbox = await session.get(ManagedMailbox, mailbox_id)
        actions = (
            await session.execute(
                select(AuditLog).where(
                    AuditLog.user_id == user.id,
                    AuditLog.action.in_(["user.developer_cleanup", "user.delete_account"]),
                )
            )
        ).scalars().all()
        assert profile is not None and profile.status == "suspended"
        assert token is not None and token.revoked_at is not None
        assert mailbox is not None and mailbox.status == "suspended"
        assert {entry.action for entry in actions} == {
            "user.developer_cleanup",
            "user.delete_account",
        }
        cleanup = next(entry for entry in actions if entry.action == "user.developer_cleanup")
        assert cleanup.detail == {
            "profile_id": profile_id,
            "profile_status": "suspended",
            "revoked_api_tokens": 1,
            "suspended_managed_mailboxes": 1,
        }

    listed = await client.get(
        "/api/v1/admin/developers",
        headers={"Authorization": f"Bearer {admin_access_token}"},
    )
    developer = next(item for item in listed.json()["developers"] if item["id"] == profile_id)
    assert developer["status"] == "suspended"
    assert developer["tokenCount"] == 0


@pytest.mark.asyncio
async def test_delete_account_stalwart_failure_restores_developer_resources(
    client,
    access_token,
    user,
    admin_user,
    session_factory,
    monkeypatch,
):
    token_plaintext = "kbm_" + "b" * 40
    profile_id, token_id, mailbox_id = await _seed_developer_resources(
        session_factory,
        user,
        admin_user,
        token_plaintext,
    )

    async def fail_delete_account(username: str) -> None:
        raise StalwartError("delete failed")

    monkeypatch.setattr(users_router.stalwart_admin, "delete_account", fail_delete_account)
    failed = await client.request(
        "DELETE",
        "/api/v1/users/account",
        headers={"Authorization": f"Bearer {access_token}"},
        json={"password": "StrongPass1"},
    )
    assert failed.status_code == 502

    async with session_factory() as session:
        restored_user = await session.get(type(user), user.id)
        profile = await session.get(DeveloperProfile, profile_id)
        token = await session.get(ApiToken, token_id)
        mailbox = await session.get(ManagedMailbox, mailbox_id)
        assert restored_user is not None and restored_user.is_active is True
        assert restored_user.token_version == user.token_version
        assert profile is not None and profile.status == "active"
        assert token is not None and token.revoked_at is None
        assert mailbox is not None and mailbox.status == "active"
