from __future__ import annotations

import pytest

from app.routers import auth as auth_router


@pytest.mark.asyncio
async def test_register_login_mailbox_send_and_refresh_flow(client, monkeypatch, fake_jmap_client):
    async def fake_create_account(username: str, display_name: str) -> str:
        return "generated-app-password"

    monkeypatch.setattr(auth_router.stalwart_admin, "create_account", fake_create_account)

    register = await client.post("/api/v1/auth/register", json={
        "username": "flowuser",
        "password": "StrongPass1",
        "display_name": "Flow User",
    })
    assert register.status_code == 201

    login = await client.post("/api/v1/auth/login", json={
        "username": "flowuser",
        "password": "StrongPass1",
    })
    assert login.status_code == 200
    tokens = login.json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    me = await client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200

    mailboxes = await client.get("/api/v1/emails/mailboxes", headers=headers)
    assert mailboxes.status_code == 200

    email_list = await client.get("/api/v1/emails/list", headers=headers, params={"mailbox_id": "mb-inbox"})
    assert email_list.status_code == 200

    send = await client.post("/api/v1/emails/send", headers=headers, json={
        "to": [{"email": "friend@example.com", "name": "Friend"}],
        "subject": "Test Mail",
        "text_body": "Hello from integration test",
    })
    assert send.status_code == 200
    assert fake_jmap_client.sent_payloads[-1]["subject"] == "Test Mail"

    refreshed = await client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert refreshed.status_code == 200
    new_access = refreshed.json()["access_token"]

    me_again = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {new_access}"})
    assert me_again.status_code == 200
