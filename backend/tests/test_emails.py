from __future__ import annotations

import pytest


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
async def test_email_detail_read_unread_star_archive_and_delete(authed_client):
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
