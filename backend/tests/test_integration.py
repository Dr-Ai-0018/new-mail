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

    direct_send = await client.patch(
        "/api/v1/users/settings",
        headers=headers,
        json={"sendDelaySeconds": 0},
    )
    assert direct_send.status_code == 200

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


@pytest.mark.asyncio
async def test_attachment_download_flow(client, user, access_token, fake_jmap_client):
    class FakeDownloadResponse:
        def __init__(self) -> None:
            self.headers = {"Content-Type": "image/png"}

        async def aclose(self) -> None:
            return None

        async def aiter_bytes(self):
            yield b"png-bytes"

    fake_jmap_client.emails_by_id["email-1"]["attachments"] = [
        {
            "blobId": "blob-preview",
            "name": "photo.png",
            "type": "image/png",
            "size": 123,
        }
    ]

    async def fake_download_blob(blob_id: str, name: str, content_type: str = "application/octet-stream"):
        assert blob_id == "blob-preview"
        assert name == "photo.png"
        assert content_type == "image/png"
        return FakeDownloadResponse()

    fake_jmap_client.download_blob = fake_download_blob
    fake_jmap_client.build_content_disposition = lambda filename: f'attachment; filename="{filename}"'

    response = await client.get(
        "/api/v1/emails/email-1/attachments/blob-preview",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert "attachment;" in response.headers["content-disposition"]
