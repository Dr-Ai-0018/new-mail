from __future__ import annotations

import pytest
from sqlalchemy import select

from app.exceptions import StalwartError
from app.models.audit_log import AuditLog
from app.models.developer import DeveloperProfile, ManagedMailbox
from app.routers import dev_api as dev_api_router
from app.routers import developer_governance as governance_router
from app.security.crypto import encrypt
from app.services import managed_mailbox as managed_mailbox_service


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _approve_developer(client, access_token: str, admin_access_token: str, quota: int = 3):
    applied = await client.post(
        "/api/v1/users/developer/apply",
        headers=_headers(access_token),
        json={"reason": "S17 governance tests", "requestedQuota": quota},
    )
    approved = await client.post(
        f"/api/v1/admin/developer/applications/{applied.json()['application']['id']}/approve",
        headers=_headers(admin_access_token),
        json={"quota": quota, "note": "S17 approved"},
    )
    return approved.json()["profile"]


async def _create_dev_token(client, access_token: str, scopes: list[str]) -> str:
    created = await client.post(
        "/api/v1/dev/tokens",
        headers=_headers(access_token),
        json={"name": "S17", "scopes": scopes},
    )
    assert created.status_code == 201
    return created.json()["token"]


@pytest.mark.asyncio
async def test_console_mailbox_mirror_reuses_shared_service(
    client,
    access_token,
    admin_access_token,
    monkeypatch,
):
    await _approve_developer(client, access_token, admin_access_token, quota=1)
    remote: list[str] = []

    async def fake_create(username: str, display_name: str) -> str:
        remote.append(f"create:{username}")
        return "console-password"

    async def fake_delete(username: str) -> None:
        remote.append(f"delete:{username}")

    monkeypatch.setattr(managed_mailbox_service.stalwart_admin, "create_account", fake_create)
    monkeypatch.setattr(managed_mailbox_service.stalwart_admin, "delete_account", fake_delete)

    created = await client.post(
        "/api/v1/dev/mailboxes",
        headers=_headers(access_token),
        json={"localpart": "consolebot", "label": "Console Bot"},
    )
    assert created.status_code == 201
    mailbox = created.json()["mailbox"]
    assert mailbox["localpart"] == "consolebot"

    listed = await client.get("/api/v1/dev/mailboxes", headers=_headers(access_token))
    assert listed.status_code == 200
    assert listed.json()["quotaUsed"] == 1
    assert listed.json()["quotaLimit"] == 1

    deleted = await client.delete(
        f"/api/v1/dev/mailboxes/{mailbox['id']}", headers=_headers(access_token)
    )
    assert deleted.status_code == 200
    assert deleted.json() == {"status": "deleted"}
    assert remote == ["create:consolebot", "delete:consolebot"]


@pytest.mark.asyncio
async def test_admin_developer_shape_quota_suspend_and_token_revocation(
    client,
    access_token,
    admin_access_token,
    session_factory,
    user,
):
    profile = await _approve_developer(client, access_token, admin_access_token, quota=3)
    token = await _create_dev_token(client, access_token, ["mailboxes:read"])
    async with session_factory() as session:
        session.add_all(
            [
                ManagedMailbox(
                    owner_user_id=user.id,
                    address=f"quota-{index}@example.test",
                    stalwart_username=f"quota-{index}",
                    encrypted_app_password=encrypt("secret"),
                    label=f"Quota {index}",
                    status="active",
                    created_via="dev_api",
                )
                for index in (1, 2)
            ]
        )
        await session.commit()

    users = await client.get("/api/v1/admin/users", headers=_headers(admin_access_token))
    target = next(item for item in users.json()["users"] if item["id"] == user.id)
    assert target["isDeveloper"] is True

    listed = await client.get("/api/v1/admin/developers", headers=_headers(admin_access_token))
    assert listed.status_code == 200
    developer = listed.json()["developers"][0]
    assert developer["id"] == profile["id"]
    assert developer["userId"] == user.id
    assert developer["tokenCount"] == 1
    assert developer["quotaUsed"] == 2

    too_low = await client.patch(
        f"/api/v1/admin/developers/{profile['id']}",
        headers=_headers(admin_access_token),
        json={"mailboxQuota": 1},
    )
    assert too_low.status_code == 409

    updated = await client.patch(
        f"/api/v1/admin/developers/{profile['id']}",
        headers=_headers(admin_access_token),
        json={"mailboxQuota": 5, "status": "suspended"},
    )
    assert updated.status_code == 200
    assert updated.json()["developer"]["mailboxQuota"] == 5
    assert updated.json()["developer"]["status"] == "suspended"
    assert updated.json()["developer"]["tokenCount"] == 0

    rejected = await client.get("/api/dev/v1/ping", headers=_headers(token))
    assert rejected.status_code == 401

    resumed = await client.patch(
        f"/api/v1/admin/developers/{profile['id']}",
        headers=_headers(admin_access_token),
        json={"status": "active"},
    )
    assert resumed.status_code == 200
    replacement = await _create_dev_token(client, access_token, ["mailboxes:read"])
    revoked = await client.post(
        f"/api/v1/admin/developers/{profile['id']}/revoke-tokens",
        headers=_headers(admin_access_token),
    )
    assert revoked.status_code == 200
    assert revoked.json() == {"status": "revoked", "count": 1}
    assert (await client.get("/api/dev/v1/ping", headers=_headers(replacement))).status_code == 401

    async with session_factory() as session:
        actions = (
            await session.execute(
                select(AuditLog.action).where(
                    AuditLog.action.in_(["admin.quota_change", "admin.dev_suspend"])
                )
            )
        ).scalars().all()
        assert set(actions) == {"admin.quota_change", "admin.dev_suspend"}


@pytest.mark.asyncio
async def test_admin_mailbox_governance_shape_filter_suspend_and_delete(
    client,
    access_token,
    admin_access_token,
    session_factory,
    user,
    monkeypatch,
):
    await _approve_developer(client, access_token, admin_access_token)
    token = await _create_dev_token(client, access_token, ["messages:read"])
    async with session_factory() as session:
        mailbox = ManagedMailbox(
            owner_user_id=user.id,
            address="governed@example.test",
            stalwart_username="governed",
            encrypted_app_password=encrypt("secret"),
            label="Governed",
            status="active",
            created_via="dev_api",
        )
        session.add(mailbox)
        await session.commit()
        await session.refresh(mailbox)
        mailbox_id = mailbox.id

    listed = await client.get(
        "/api/v1/admin/managed-mailboxes",
        headers=_headers(admin_access_token),
        params={"owner": user.id, "status": "active"},
    )
    assert listed.status_code == 200
    item = listed.json()["mailboxes"][0]
    assert item["ownerUserId"] == user.id
    assert item["ownerUsername"] == user.username

    suspended = await client.patch(
        f"/api/v1/admin/managed-mailboxes/{mailbox_id}",
        headers=_headers(admin_access_token),
        json={"status": "suspended"},
    )
    assert suspended.status_code == 200
    assert suspended.json()["mailbox"]["status"] == "suspended"
    blocked = await client.get(
        f"/api/dev/v1/mailboxes/{mailbox_id}/messages", headers=_headers(token)
    )
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "mailbox_suspended"

    deleted_remote: list[str] = []

    async def fake_delete(username: str) -> None:
        deleted_remote.append(username)

    monkeypatch.setattr(managed_mailbox_service.stalwart_admin, "delete_account", fake_delete)
    deleted = await client.delete(
        f"/api/v1/admin/managed-mailboxes/{mailbox_id}",
        headers=_headers(admin_access_token),
    )
    assert deleted.status_code == 200
    assert deleted.json() == {"status": "deleted"}
    assert deleted_remote == ["governed"]


@pytest.mark.asyncio
async def test_dev_metrics_admin_stats_and_health(
    client,
    access_token,
    admin_access_token,
    session_factory,
    user,
    fake_jmap_client,
    monkeypatch,
):
    await _approve_developer(client, access_token, admin_access_token)
    token = await _create_dev_token(client, access_token, ["mailboxes:read"])
    ping = await client.get("/api/dev/v1/ping", headers=_headers(token))
    assert ping.status_code == 200
    scope_error = await client.get("/api/dev/v1/mailboxes/999/messages", headers=_headers(token))
    assert scope_error.status_code == 403

    upstream_token = await _create_dev_token(client, access_token, ["messages:read"])
    async with session_factory() as session:
        mailbox = ManagedMailbox(
            owner_user_id=user.id,
            address="metrics@example.test",
            stalwart_username="metrics",
            encrypted_app_password=encrypt("secret"),
            label="Metrics",
            status="active",
            created_via="dev_api",
        )
        session.add(mailbox)
        await session.commit()
        await session.refresh(mailbox)
        mailbox_id = mailbox.id

    async def fail_query_emails(**kwargs):
        raise StalwartError("upstream unavailable")

    monkeypatch.setattr(fake_jmap_client, "query_emails", fail_query_emails)
    monkeypatch.setattr(dev_api_router, "build_managed_jmap_client", lambda mailbox: fake_jmap_client)
    upstream_error = await client.get(
        f"/api/dev/v1/mailboxes/{mailbox_id}/messages",
        headers=_headers(upstream_token),
    )
    assert upstream_error.status_code == 502

    overview = await client.get("/api/v1/dev/stats/overview", headers=_headers(access_token))
    assert overview.status_code == 200
    assert overview.json()["apiCalls"] >= 1
    assert overview.json()["errors"] >= 1
    logs = await client.get("/api/v1/dev/stats/logs", headers=_headers(access_token))
    assert logs.status_code == 200
    assert {item["path"] for item in logs.json()["logs"]} == {
        "/api/dev/v1/ping",
        "/api/dev/v1/mailboxes/999/messages",
        f"/api/dev/v1/mailboxes/{mailbox_id}/messages",
    }
    upstream_log = next(
        item
        for item in logs.json()["logs"]
        if item["path"] == f"/api/dev/v1/mailboxes/{mailbox_id}/messages"
    )
    assert upstream_log["status"] == 502

    admin_stats = await client.get("/api/v1/admin/stats/overview", headers=_headers(admin_access_token))
    assert admin_stats.status_code == 200
    assert admin_stats.json()["totalDevelopers"] == 1
    token_stats = await client.get("/api/v1/admin/stats/tokens", headers=_headers(admin_access_token))
    assert token_stats.status_code == 200
    assert token_stats.json()["tokens"][0]["apiCalls"] >= 1

    async def fake_list_accounts():
        return []

    monkeypatch.setattr(governance_router.stalwart_admin, "list_accounts", fake_list_accounts)
    health = await client.get("/api/v1/admin/health", headers=_headers(admin_access_token))
    assert health.status_code == 200
    assert health.json()["status"] == "healthy"
    assert set(health.json()["services"]) == {"database", "redis", "stalwart"}

    outbox_metrics = await client.get("/api/v1/admin/outbox/metrics", headers=_headers(admin_access_token))
    assert outbox_metrics.status_code == 200
    assert outbox_metrics.json() == {
        "status": "healthy",
        "pending": 0,
        "processing": 0,
        "uncertain": 0,
        "failed": 0,
    }
