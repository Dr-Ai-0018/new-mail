from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit_log import AuditLog
from app.models.developer import ApiToken, DeveloperProfile, ManagedMailbox
from app.models.system_config import SystemConfig
from app.models.user import User
from app.security.crypto import decrypt, encrypt
from app.security.jwt import create_access_token
from app.security.password import hash_password
from app.services.dev_auth import hash_api_token
from app.routers import dev_api as dev_api_router
from app.services import managed_mailbox as managed_mailbox_service


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _apply_and_approve(client, access_token: str, admin_access_token: str, quota: int = 17):
    applied = await client.post(
        "/api/v1/users/developer/apply",
        headers=_headers(access_token),
        json={"reason": "Transactional email integration", "requestedQuota": 25},
    )
    assert applied.status_code == 201
    application_id = applied.json()["application"]["id"]
    approved = await client.post(
        f"/api/v1/admin/developer/applications/{application_id}/approve",
        headers=_headers(admin_access_token),
        json={"quota": quota, "note": "Approved for testing"},
    )
    assert approved.status_code == 200
    return approved.json()


async def _make_dev_token(client, access_token: str, admin_access_token: str, scopes: list[str], quota: int = 3):
    await _apply_and_approve(client, access_token, admin_access_token, quota=quota)
    created = await client.post(
        "/api/v1/dev/tokens",
        headers=_headers(access_token),
        json={"name": "S15", "scopes": scopes},
    )
    assert created.status_code == 201
    return created.json()["token"]


@pytest.mark.asyncio
async def test_dev_mailbox_crud_quota_reserved_names_and_audit(
    client,
    access_token,
    admin_access_token,
    session_factory,
    user,
    monkeypatch,
):
    token = await _make_dev_token(
        client,
        access_token,
        admin_access_token,
        ["mailboxes:read", "mailboxes:write"],
        quota=1,
    )
    created_remote: list[str] = []
    deleted_remote: list[str] = []

    async def fake_create(username: str, display_name: str) -> str:
        created_remote.append(username)
        return "managed-password"

    async def fake_delete(username: str) -> None:
        deleted_remote.append(username)

    monkeypatch.setattr(managed_mailbox_service.stalwart_admin, "create_account", fake_create)
    monkeypatch.setattr(managed_mailbox_service.stalwart_admin, "delete_account", fake_delete)

    reserved = await client.post(
        "/api/dev/v1/mailboxes",
        headers=_headers(token),
        json={"localpart": "postmaster", "label": "Nope"},
    )
    assert reserved.status_code == 422
    assert reserved.json()["error"]["code"] == "validation_error"

    created = await client.post(
        "/api/dev/v1/mailboxes",
        headers=_headers(token),
        json={"localpart": "buildbot", "label": "Build Bot"},
    )
    assert created.status_code == 201
    mailbox = created.json()["mailbox"]
    assert mailbox["address"] == "buildbot@example.test"
    assert created_remote == ["buildbot"]

    listed = await client.get("/api/dev/v1/mailboxes", headers=_headers(token))
    assert listed.status_code == 200
    assert listed.json()["quotaUsed"] == 1
    assert listed.json()["quotaLimit"] == 1

    over_quota = await client.post(
        "/api/dev/v1/mailboxes",
        headers=_headers(token),
        json={"localpart": "secondbot", "label": "Second"},
    )
    assert over_quota.status_code == 403
    assert over_quota.json()["error"]["code"] == "quota_exceeded"

    deleted = await client.delete(
        f"/api/dev/v1/mailboxes/{mailbox['id']}",
        headers=_headers(token),
    )
    assert deleted.status_code == 200
    assert deleted_remote == ["buildbot"]

    async with session_factory() as session:
        actions = (
            await session.execute(
                select(AuditLog.action).where(
                    AuditLog.action.in_(["dev.mailbox_create", "dev.mailbox_delete"])
                )
            )
        ).scalars().all()
        assert set(actions) == {"dev.mailbox_create", "dev.mailbox_delete"}


@pytest.mark.asyncio
async def test_dev_mailbox_cross_owner_is_hidden(
    client,
    access_token,
    admin_access_token,
    session_factory,
    user,
):
    token = await _make_dev_token(
        client,
        access_token,
        admin_access_token,
        ["mailboxes:read", "mailboxes:write", "messages:read"],
    )
    async with session_factory() as session:
        other = User(
            username="mailowner",
            email="mailowner@example.test",
            display_name="Mailbox Owner",
            hashed_password=hash_password("StrongPass1"),
            stalwart_username="mailowner",
            encrypted_app_password=encrypt("password"),
            settings={},
        )
        session.add(other)
        await session.flush()
        mailbox = ManagedMailbox(
            owner_user_id=other.id,
            address="secretbox@example.test",
            stalwart_username="secretbox",
            encrypted_app_password=encrypt("secret"),
            label="Secret",
            status="active",
            created_via="dev_api",
        )
        session.add(mailbox)
        await session.commit()
        await session.refresh(mailbox)
        mailbox_id = mailbox.id

    hidden = await client.get(
        f"/api/dev/v1/mailboxes/{mailbox_id}/messages",
        headers=_headers(token),
    )
    assert hidden.status_code == 404
    assert hidden.json()["error"]["code"] == "not_found"


@pytest.mark.asyncio
async def test_dev_mailbox_delete_restores_remote_account_when_db_commit_fails(
    client,
    access_token,
    admin_access_token,
    session_factory,
    user,
    monkeypatch,
):
    token = await _make_dev_token(
        client,
        access_token,
        admin_access_token,
        ["mailboxes:write"],
    )
    async with session_factory() as session:
        mailbox = ManagedMailbox(
            owner_user_id=user.id,
            address="compensate@example.test",
            stalwart_username="compensate",
            encrypted_app_password=encrypt("old-password"),
            label="Compensate",
            status="active",
            created_via="dev_api",
        )
        session.add(mailbox)
        await session.commit()
        await session.refresh(mailbox)
        mailbox_id = mailbox.id

    operations: list[str] = []
    fail_next_commit = {"value": False}
    original_commit = AsyncSession.commit

    async def fake_delete(username: str) -> None:
        operations.append(f"delete:{username}")
        fail_next_commit["value"] = True

    async def fake_create(username: str, display_name: str) -> str:
        operations.append(f"create:{username}")
        return "replacement-password"

    async def flaky_commit(self) -> None:
        if fail_next_commit["value"]:
            fail_next_commit["value"] = False
            raise RuntimeError("simulated database commit failure")
        await original_commit(self)

    monkeypatch.setattr(managed_mailbox_service.stalwart_admin, "delete_account", fake_delete)
    monkeypatch.setattr(managed_mailbox_service.stalwart_admin, "create_account", fake_create)
    monkeypatch.setattr(AsyncSession, "commit", flaky_commit)

    response = await client.delete(
        f"/api/dev/v1/mailboxes/{mailbox_id}",
        headers=_headers(token),
    )
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "upstream_error"
    assert operations == ["delete:compensate", "create:compensate"]

    async with session_factory() as session:
        restored = await session.get(ManagedMailbox, mailbox_id)
        assert restored is not None
        assert decrypt(restored.encrypted_app_password) == "replacement-password"


@pytest.mark.asyncio
async def test_dev_message_full_flow_with_fake_jmap(
    client,
    access_token,
    admin_access_token,
    session_factory,
    user,
    fake_jmap_client,
    monkeypatch,
):
    token = await _make_dev_token(
        client,
        access_token,
        admin_access_token,
        ["messages:read", "messages:send", "messages:write"],
    )
    async with session_factory() as session:
        mailbox = ManagedMailbox(
            owner_user_id=user.id,
            address="robot@example.test",
            stalwart_username="robot",
            encrypted_app_password=encrypt("secret"),
            label="Robot",
            status="active",
            created_via="dev_api",
        )
        session.add(mailbox)
        await session.commit()
        await session.refresh(mailbox)
        mailbox_id = mailbox.id

    monkeypatch.setattr(dev_api_router, "build_managed_jmap_client", lambda mailbox: fake_jmap_client)

    listed = await client.get(
        f"/api/dev/v1/mailboxes/{mailbox_id}/messages",
        headers=_headers(token),
        params={"folder": "inbox", "unread": "true", "limit": 1},
    )
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()["messages"]] == ["email-1"]

    searched = await client.get(
        f"/api/dev/v1/mailboxes/{mailbox_id}/messages",
        headers=_headers(token),
        params={"folder": "inbox", "unread": "true", "q": "hello"},
    )
    assert searched.status_code == 200
    assert [item["id"] for item in searched.json()["messages"]] == ["email-1"]

    detail = await client.get(
        f"/api/dev/v1/mailboxes/{mailbox_id}/messages/email-1",
        headers=_headers(token),
    )
    assert detail.status_code == 200
    assert detail.json()["message"]["subject"] == "Hello"

    sent = await client.post(
        f"/api/dev/v1/mailboxes/{mailbox_id}/messages/send",
        headers=_headers(token),
        json={
            "to": ["friend@example.com"],
            "subject": "API hello",
            "text_body": "Hello from API",
        },
    )
    assert sent.status_code == 200
    assert sent.json() == {"status": "sent", "messageId": "sent-1"}
    assert fake_jmap_client.sent_payloads[0]["from_email"] == "robot@example.test"

    marked = await client.post(
        f"/api/dev/v1/mailboxes/{mailbox_id}/messages/batch",
        headers=_headers(token),
        json={"action": "read", "ids": ["email-1"]},
    )
    assert marked.status_code == 200
    assert fake_jmap_client.emails_by_id["email-1"]["keywords"]["$seen"] is True

    moved = await client.post(
        f"/api/dev/v1/mailboxes/{mailbox_id}/messages/batch",
        headers=_headers(token),
        json={"action": "move", "ids": ["email-1"], "folder": "archive"},
    )
    assert moved.status_code == 200
    assert fake_jmap_client.emails_by_id["email-1"]["mailboxIds"] == {"mb-archive": True}

    deleted = await client.delete(
        f"/api/dev/v1/mailboxes/{mailbox_id}/messages/email-1",
        headers=_headers(token),
    )
    assert deleted.status_code == 200
    assert "email-1" not in fake_jmap_client.emails_by_id


@pytest.mark.asyncio
async def test_dev_rate_limit_and_send_redline_fail_closed(
    client,
    access_token,
    admin_access_token,
    session_factory,
    user,
    fake_jmap_client,
    monkeypatch,
):
    token = await _make_dev_token(
        client,
        access_token,
        admin_access_token,
        ["mailboxes:read", "messages:send"],
    )
    async with session_factory() as session:
        session.add(SystemConfig(key="dev_api_rate_limit_per_minute", value=2, updated_by=user.id))
        session.add(SystemConfig(key="developer_send_limit_per_hour", value=1, updated_by=user.id))
        mailbox = ManagedMailbox(
            owner_user_id=user.id,
            address="ratelimit@example.test",
            stalwart_username="ratelimit",
            encrypted_app_password=encrypt("secret"),
            label="Rate Limit",
            status="active",
            created_via="dev_api",
        )
        session.add(mailbox)
        await session.commit()
        await session.refresh(mailbox)
        mailbox_id = mailbox.id

    first = await client.get("/api/dev/v1/mailboxes", headers=_headers(token))
    second = await client.get("/api/dev/v1/mailboxes", headers=_headers(token))
    limited = await client.get("/api/dev/v1/mailboxes", headers=_headers(token))
    assert first.status_code == second.status_code == 200
    assert limited.status_code == 429
    assert limited.headers["retry-after"] == "60"

    import app.redis as redis_module

    await redis_module.redis_client.flushall()
    monkeypatch.setattr(dev_api_router, "build_managed_jmap_client", lambda mailbox: fake_jmap_client)
    first_send = await client.post(
        f"/api/dev/v1/mailboxes/{mailbox_id}/messages/send",
        headers=_headers(token),
        json={"to": ["friend@example.com"], "text_body": "first send"},
    )
    redline = await client.post(
        f"/api/dev/v1/mailboxes/{mailbox_id}/messages/send",
        headers=_headers(token),
        json={"to": ["friend@example.com"], "text_body": "second send"},
    )
    assert first_send.status_code == 200
    assert redline.status_code == 429
    assert redline.headers["retry-after"] == "3600"

    await redis_module.redis_client.flushall()
    redis_module.redis_client = None
    rejected = await client.post(
        f"/api/dev/v1/mailboxes/{mailbox_id}/messages/send",
        headers=_headers(token),
        json={"to": ["friend@example.com"], "text_body": "must fail closed"},
    )
    assert rejected.status_code == 503
    assert rejected.json()["error"]["code"] == "rate_limited"


@pytest.mark.asyncio
async def test_dev_api_rejects_missing_and_invalid_bearer_tokens(client):
    missing = await client.get("/api/dev/v1/ping")
    assert missing.status_code == 401
    assert missing.json()["error"]["code"] == "unauthorized"

    invalid = await client.get("/api/dev/v1/ping", headers=_headers("kbm_invalid"))
    assert invalid.status_code == 401
    assert invalid.json()["error"]["code"] == "unauthorized"


@pytest.mark.asyncio
async def test_application_approval_quota_override_and_audit_flow(
    client, access_token, admin_access_token, session_factory, user
):
    applied = await client.post(
        "/api/v1/users/developer/apply",
        headers=_headers(access_token),
        json={"reason": "Build an order notification service", "requestedQuota": 40},
    )
    assert applied.status_code == 201
    application = applied.json()["application"]
    assert application["status"] == "pending"
    assert application["requestedQuota"] == 40

    duplicate = await client.post(
        "/api/v1/users/developer/apply",
        headers=_headers(access_token),
        json={"reason": "Duplicate", "requestedQuota": 10},
    )
    assert duplicate.status_code == 409

    queue = await client.get(
        "/api/v1/admin/developer/applications",
        headers=_headers(admin_access_token),
        params={"status": "pending"},
    )
    assert queue.status_code == 200
    assert [item["id"] for item in queue.json()["applications"]] == [application["id"]]

    approved = await client.post(
        f"/api/v1/admin/developer/applications/{application['id']}/approve",
        headers=_headers(admin_access_token),
        json={"quota": 12, "note": "Start small"},
    )
    assert approved.status_code == 200
    assert approved.json()["application"]["status"] == "approved"
    assert approved.json()["profile"]["mailboxQuota"] == 12

    latest = await client.get(
        "/api/v1/users/developer/application",
        headers=_headers(access_token),
    )
    assert latest.status_code == 200
    assert latest.json()["application"]["reviewNote"] == "Start small"

    async with session_factory() as session:
        profile = (
            await session.execute(select(DeveloperProfile).where(DeveloperProfile.user_id == user.id))
        ).scalar_one()
        assert profile.mailbox_quota == 12
        actions = (
            await session.execute(
                select(AuditLog.action).where(AuditLog.action.in_(["dev.apply", "dev.approve"]))
            )
        ).scalars().all()
        assert set(actions) == {"dev.apply", "dev.approve"}


@pytest.mark.asyncio
async def test_rejection_requires_reason_and_enforces_cooldown(
    client, access_token, admin_access_token
):
    applied = await client.post(
        "/api/v1/users/developer/apply",
        headers=_headers(access_token),
        json={"reason": "Test rejected application"},
    )
    application_id = applied.json()["application"]["id"]

    missing_reason = await client.post(
        f"/api/v1/admin/developer/applications/{application_id}/reject",
        headers=_headers(admin_access_token),
        json={"note": "   "},
    )
    assert missing_reason.status_code == 422

    rejected = await client.post(
        f"/api/v1/admin/developer/applications/{application_id}/reject",
        headers=_headers(admin_access_token),
        json={"note": "Please provide a clearer use case"},
    )
    assert rejected.status_code == 200
    assert rejected.json()["application"]["status"] == "rejected"
    assert rejected.json()["profile"] is None

    cooldown = await client.post(
        "/api/v1/users/developer/apply",
        headers=_headers(access_token),
        json={"reason": "Retry too soon"},
    )
    assert cooldown.status_code == 429


@pytest.mark.asyncio
async def test_token_plaintext_hash_auth_throttle_and_revocation(
    client, access_token, admin_access_token, session_factory, user
):
    approved = await _apply_and_approve(client, access_token, admin_access_token)
    assert approved["profile"]["mailboxQuota"] == 17

    created = await client.post(
        "/api/v1/dev/tokens",
        headers=_headers(access_token),
        json={"name": "CI", "scopes": ["mailboxes:read", "messages:send"], "expiresInDays": 30},
    )
    assert created.status_code == 201
    created_body = created.json()
    plaintext = created_body["token"]
    token_info = created_body["apiToken"]
    assert plaintext.startswith("kbm_")
    assert len(plaintext) == 44
    assert token_info["prefix"] == plaintext[:12]

    no_scope = await client.post(
        "/api/v1/dev/tokens",
        headers=_headers(access_token),
        json={"name": "No scope", "scopes": []},
    )
    scope_rejected = await client.get(
        "/api/dev/v1/ping",
        headers=_headers(no_scope.json()["token"]),
    )
    assert scope_rejected.status_code == 403
    assert scope_rejected.json()["error"]["code"] == "scope_missing"

    listed = await client.get("/api/v1/dev/tokens", headers=_headers(access_token))
    assert listed.status_code == 200
    assert "token" not in listed.json()["tokens"][0]

    ping = await client.get("/api/dev/v1/ping", headers=_headers(plaintext))
    assert ping.status_code == 200
    assert ping.json()["userId"] == user.id

    async with session_factory() as session:
        stored = (
            await session.execute(select(ApiToken).where(ApiToken.id == token_info["id"]))
        ).scalar_one()
        assert stored.token_hash == hash_api_token(plaintext)
        assert stored.token_hash != plaintext
        assert stored.last_used_at is not None
        first_used_at = stored.last_used_at

    ping_again = await client.get("/api/dev/v1/ping", headers=_headers(plaintext))
    assert ping_again.status_code == 200
    async with session_factory() as session:
        second_used_at = (await session.get(ApiToken, token_info["id"])).last_used_at
        assert second_used_at == first_used_at

    revoked = await client.delete(
        f"/api/v1/dev/tokens/{token_info['id']}",
        headers=_headers(access_token),
    )
    assert revoked.status_code == 200
    assert revoked.json() == {"status": "revoked"}

    rejected = await client.get("/api/dev/v1/ping", headers=_headers(plaintext))
    assert rejected.status_code == 401
    assert rejected.json()["error"]["code"] == "token_revoked"


@pytest.mark.asyncio
async def test_expired_token_suspended_profile_and_user_isolation(
    client, access_token, admin_access_token, session_factory, user
):
    await _apply_and_approve(client, access_token, admin_access_token)
    first = await client.post(
        "/api/v1/dev/tokens",
        headers=_headers(access_token),
        json={"name": "Expiring", "scopes": ["mailboxes:read"]},
    )
    first_plaintext = first.json()["token"]
    first_id = first.json()["apiToken"]["id"]

    async with session_factory() as session:
        token = await session.get(ApiToken, first_id)
        token.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        await session.commit()

    expired = await client.get("/api/dev/v1/ping", headers=_headers(first_plaintext))
    assert expired.status_code == 401
    assert expired.json()["error"]["code"] == "unauthorized"

    second_user = User(
        username="otherdev",
        email="otherdev@example.test",
        display_name="Other Developer",
        hashed_password=hash_password("StrongPass1"),
        stalwart_username="otherdev",
        encrypted_app_password=encrypt("other-app-password"),
        settings={},
    )
    async with session_factory() as session:
        session.add(second_user)
        await session.commit()
        await session.refresh(second_user)
    second_access = create_access_token(second_user.id, second_user.username, second_user.token_version)
    await _apply_and_approve(client, second_access, admin_access_token, quota=8)
    second_token_response = await client.post(
        "/api/v1/dev/tokens",
        headers=_headers(second_access),
        json={"name": "Other", "scopes": ["mailboxes:read"]},
    )
    second_plaintext = second_token_response.json()["token"]
    second_token_id = second_token_response.json()["apiToken"]["id"]

    cannot_revoke_other = await client.delete(
        f"/api/v1/dev/tokens/{second_token_id}",
        headers=_headers(access_token),
    )
    assert cannot_revoke_other.status_code == 404
    isolated_ping = await client.get("/api/dev/v1/ping", headers=_headers(second_plaintext))
    assert isolated_ping.status_code == 200
    assert isolated_ping.json()["userId"] == second_user.id
    assert isolated_ping.json()["userId"] != user.id

    async with session_factory() as session:
        profile = (
            await session.execute(select(DeveloperProfile).where(DeveloperProfile.user_id == second_user.id))
        ).scalar_one()
        profile.status = "suspended"
        await session.commit()

    suspended = await client.get("/api/dev/v1/ping", headers=_headers(second_plaintext))
    assert suspended.status_code == 401
    assert suspended.json()["error"]["code"] == "unauthorized"

    async with session_factory() as session:
        active_profile = (
            await session.execute(
                select(DeveloperProfile).where(DeveloperProfile.user_id == second_user.id)
            )
        ).scalar_one()
        active_profile.status = "active"
        disabled_user = await session.get(User, second_user.id)
        disabled_user.is_active = False
        await session.commit()

    inactive_owner = await client.get("/api/dev/v1/ping", headers=_headers(second_plaintext))
    assert inactive_owner.status_code == 401
    assert inactive_owner.json()["error"]["code"] == "unauthorized"
