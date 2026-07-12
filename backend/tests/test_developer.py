from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.models.audit_log import AuditLog
from app.models.developer import ApiToken, DeveloperProfile
from app.models.user import User
from app.security.crypto import encrypt
from app.security.jwt import create_access_token
from app.security.password import hash_password
from app.services.dev_auth import hash_api_token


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
        email="otherdev@example.com",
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
