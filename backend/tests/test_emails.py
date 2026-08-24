from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.config import Settings
from app.models.audit_log import AuditLog
from app.models.user import User
from app.services.delayed_send import flush_due_messages


async def _set_send_delay(session_factory, user_id: int, seconds: int) -> None:
    async with session_factory() as session:
        result = await session.execute(select(User).where(User.id == user_id))
        user = result.scalar_one()
        user.settings = {**(user.settings or {}), "sendDelaySeconds": seconds}
        await session.commit()


def _send_payload(subject: str = "Undo me") -> dict:
    return {
        "to": [{"email": "recipient@example.com", "name": "Recipient"}],
        "cc": [{"email": "cc@example.com", "name": "CC Recipient"}],
        "bcc": [],
        "subject": subject,
        "text_body": "Original body",
        "html_body": "<p>Original body</p>",
        "attachments": [],
    }


@pytest.mark.asyncio
async def test_send_delay_zero_preserves_direct_send(
    authed_client, fake_jmap_client, session_factory, user
):
    await _set_send_delay(session_factory, user.id, 0)

    response = await authed_client.post("/api/v1/emails/send", json=_send_payload("Send now"))

    assert response.status_code == 200
    assert response.json() == {"status": "sent", "email_id": "sent-1"}
    assert len(fake_jmap_client.sent_payloads) == 1
    async with session_factory() as session:
        result = await session.execute(
            select(AuditLog).where(
                AuditLog.action == "email.send",
                AuditLog.detail["subject"].as_string() == "Send now",
            )
        )
        detail = result.scalar_one().detail
    assert detail["to_count"] == 1
    assert detail["cc_count"] == 1
    assert detail["bcc_count"] == 0


@pytest.mark.asyncio
async def test_delayed_send_is_persisted_and_can_be_cancelled(
    authed_client, fake_jmap_client, session_factory, user
):
    await _set_send_delay(session_factory, user.id, 10)

    queued = await authed_client.post("/api/v1/emails/send", json=_send_payload())

    assert queued.status_code == 200
    queued_body = queued.json()
    assert queued_body["status"] == "queued"
    assert queued_body["outboxId"]
    assert queued_body["sendAt"].endswith("Z")
    assert fake_jmap_client.sent_payloads == []

    cancelled = await authed_client.post(
        f"/api/v1/emails/outbox/{queued_body['outboxId']}/cancel"
    )
    assert cancelled.status_code == 200
    cancelled_body = cancelled.json()
    assert cancelled_body["status"] == "cancelled"
    assert cancelled_body["message"]["subject"] == "Undo me"
    assert cancelled_body["message"]["text_body"] == "Original body"
    assert cancelled_body["message"]["cc"] == [
        {"email": "cc@example.com", "name": "CC Recipient"}
    ]
    assert fake_jmap_client.sent_payloads == []
    async with session_factory() as session:
        result = await session.execute(
            select(AuditLog).where(
                AuditLog.action == "email.send_scheduled",
                AuditLog.detail["subject"].as_string() == "Undo me",
            )
        )
        detail = result.scalar_one().detail
    assert detail["to_count"] == 1
    assert detail["cc_count"] == 1
    assert detail["bcc_count"] == 0


@pytest.mark.asyncio
async def test_worker_recovers_persisted_due_email_and_late_cancel_returns_409(
    authed_client, fake_jmap_client, session_factory, user
):
    await _set_send_delay(session_factory, user.id, 10)
    queued = await authed_client.post("/api/v1/emails/send", json=_send_payload("Recovered"))
    outbox_id = queued.json()["outboxId"]

    sent = await flush_due_messages(
        now=datetime.now(timezone.utc) + timedelta(seconds=11),
        jmap_factory=lambda _: fake_jmap_client,
    )

    assert sent == 1
    assert len(fake_jmap_client.sent_payloads) == 1
    assert fake_jmap_client.sent_payloads[0]["subject"] == "Recovered"
    async with session_factory() as session:
        result = await session.execute(
            select(AuditLog).where(
                AuditLog.action == "email.send",
                AuditLog.detail["subject"].as_string() == "Recovered",
            )
        )
        detail = result.scalar_one().detail
    assert detail["to_count"] == 1
    assert detail["cc_count"] == 1
    assert detail["bcc_count"] == 0

    too_late = await authed_client.post(f"/api/v1/emails/outbox/{outbox_id}/cancel")
    assert too_late.status_code == 409
    assert too_late.json()["message"] == "already_sent"


@pytest.mark.asyncio
async def test_list_emails_supports_mailbox_and_filter_queries(authed_client):
    mailbox_list = await authed_client.get("/api/v1/emails/list", params={"mailbox_id": "mb-inbox"})
    assert mailbox_list.status_code == 200
    assert mailbox_list.json()["total"] == 2

    flagged = await authed_client.get("/api/v1/emails/list", params={"flagged": "true"})
    assert flagged.status_code == 200
    assert flagged.json()["emails"][0]["id"] == "email-2"

    unread = await authed_client.get("/api/v1/emails/list", params={"unread": "true"})
    assert unread.status_code == 200
    assert unread.json()["emails"][0]["id"] == "email-1"

    has_attachment = await authed_client.get("/api/v1/emails/list", params={"hasAttachment": "true"})
    assert has_attachment.status_code == 200
    assert has_attachment.json()["emails"][0]["id"] == "email-2"


@pytest.mark.asyncio
async def test_email_detail_read_unread_star_archive_and_delete(authed_client, fake_jmap_client):
    detail = await authed_client.get("/api/v1/emails/email-1")
    assert detail.status_code == 200
    assert detail.json()["email"]["subject"] == "Hello"

    mark_read = await authed_client.patch("/api/v1/emails/email-1/read")
    assert mark_read.status_code == 200

    mark_unread = await authed_client.patch("/api/v1/emails/email-1/unread")
    assert mark_unread.status_code == 200

    star = await authed_client.patch("/api/v1/emails/email-1/star")
    assert star.status_code == 200

    unstar = await authed_client.patch("/api/v1/emails/email-1/unstar")
    assert unstar.status_code == 200

    archive = await authed_client.patch("/api/v1/emails/email-1/archive")
    assert archive.status_code == 200

    deleted = await authed_client.delete("/api/v1/emails/email-1")
    assert deleted.status_code == 200
    assert fake_jmap_client.emails_by_id["email-1"]["mailboxIds"] == {"mb-trash": True}


@pytest.mark.asyncio
async def test_batch_operations_cover_multiple_actions(authed_client):
    read = await authed_client.post("/api/v1/emails/batch", json={
        "ids": ["email-1", "email-2"],
        "action": "read",
    })
    assert read.status_code == 200
    assert read.json()["success"] == 2

    star = await authed_client.post("/api/v1/emails/batch", json={
        "ids": ["email-1"],
        "action": "star",
    })
    assert star.status_code == 200
    assert star.json()["success"] == 1

    archive = await authed_client.post("/api/v1/emails/batch", json={
        "ids": ["email-1", "email-2"],
        "action": "archive",
    })
    assert archive.status_code == 200
    assert archive.json()["success"] == 2

    move_missing_target = await authed_client.post("/api/v1/emails/batch", json={
        "ids": ["email-1"],
        "action": "move",
    })
    assert move_missing_target.status_code == 400


@pytest.mark.asyncio
async def test_thread_endpoint_returns_sorted_thread(authed_client):
    response = await authed_client.get("/api/v1/emails/threads/email-1")
    assert response.status_code == 200
    data = response.json()
    assert data["threadId"] == "thread-1"
    assert [item["id"] for item in data["emails"]] == ["email-1", "email-2"]


@pytest.mark.asyncio
async def test_save_draft_persists_to_drafts_mailbox(authed_client, fake_jmap_client):
    response = await authed_client.post("/api/v1/emails/drafts", json={
        "subject": "Draft subject",
        "textBody": "Half written draft",
        "to": [{"email": "draft@example.com", "name": "Draft User"}],
    })
    assert response.status_code == 200
    draft_id = response.json()["draftId"]
    assert draft_id in fake_jmap_client.saved_draft_ids

    drafts_mailbox = await fake_jmap_client.get_mailbox_by_role("drafts")
    listed = await authed_client.get("/api/v1/emails/list", params={"mailbox_id": drafts_mailbox["id"]})
    assert listed.status_code == 200
    assert any(email["id"] == draft_id for email in listed.json()["emails"])
    created = fake_jmap_client.emails_by_id[draft_id]
    assert created["keywords"]["$draft"] is True
    assert created["mailboxIds"] == {drafts_mailbox["id"]: True}


@pytest.mark.asyncio
async def test_filter_rule_crud(authed_client):
    listed = await authed_client.get("/api/v1/emails/filters")
    assert listed.status_code == 200
    assert listed.json()["filters"] == []

    created = await authed_client.post("/api/v1/emails/filters", json={
        "name": "Boss Mail",
        "conditions": [{"field": "from", "operator": "contains", "value": "boss@example.com"}],
        "actions": [{"type": "move", "value": "Archive"}],
        "enabled": True,
        "priority": 10,
    })
    assert created.status_code == 201
    filter_id = created.json()["filter"]["id"]

    updated = await authed_client.patch(f"/api/v1/emails/filters/{filter_id}", json={
        "name": "Boss Mail Updated",
        "conditions": [{"field": "subject", "operator": "contains", "value": "Hello"}],
        "actions": [{"type": "star"}],
        "enabled": True,
        "priority": 5,
    })
    assert updated.status_code == 200
    assert updated.json()["filter"]["name"] == "Boss Mail Updated"

    deleted = await authed_client.delete(f"/api/v1/emails/filters/{filter_id}")
    assert deleted.status_code == 200
    assert deleted.json()["status"] == "ok"


def test_settings_parse_cors_origins_from_csv():
    settings = Settings(
        _env_file=None,
        debug=True,
        secret_key="test-secret",
        jwt_secret="test-jwt-secret",
        aes_key="12345678901234567890123456789012",
        cors_origins="http://localhost:5200,https://mail.example.com",
    )
    assert settings.cors_origins == ["http://localhost:5200", "https://mail.example.com"]


def test_settings_parse_cors_origins_default():
    settings = Settings(
        _env_file=None,
        debug=True,
        secret_key="test-secret",
        jwt_secret="test-jwt-secret",
        aes_key="12345678901234567890123456789012",
    )
    assert settings.cors_origins == ["http://127.0.0.1:5200", "http://localhost:5200"]


# 下面三个走的是环境变量来源（EnvSettingsSource），跟上面直接传参（InitSettingsSource）
# 是两条不同的路。pydantic-settings 只在环境变量这条路上对复合类型做提前 json.loads，
# 所以只有这三个能挡住 cors_origins 的 NoDecode 注解被误删。
@pytest.mark.parametrize(
    "raw,expected",
    [
        ("https://mail.example.com", ["https://mail.example.com"]),
        (
            "https://a.example.com,https://b.example.com",
            ["https://a.example.com", "https://b.example.com"],
        ),
        ('["https://mail.example.com"]', ["https://mail.example.com"]),
    ],
    ids=["bare", "csv", "json-array"],
)
def test_settings_parse_cors_origins_from_env(monkeypatch, raw, expected):
    monkeypatch.setenv("CORS_ORIGINS", raw)
    settings = Settings(_env_file=None)
    assert settings.cors_origins == expected


def test_default_development_jwt_placeholder_meets_hs256_minimum_length():
    settings = Settings(_env_file=None, debug=True)
    assert len(settings.jwt_secret.encode()) >= 32
