from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

import pytest
from redis.exceptions import RedisError

from app.services import delayed_send


def _payload(subject: str) -> tuple[dict, dict]:
    send_payload = {
        "to": [{"email": "recipient@example.com", "name": "Recipient"}],
        "cc": [],
        "bcc": [],
        "subject": subject,
        "text_body": "Body",
        "html_body": "<p>Body</p>",
        "attachments": [],
    }
    return send_payload, dict(send_payload)


async def _enqueue(outbox_id: str, user_id: int, now: datetime, subject: str) -> None:
    send_payload, original_message = _payload(subject)
    await delayed_send.enqueue_delayed_email(
        outbox_id=outbox_id,
        user_id=user_id,
        send_at=now,
        send_payload=send_payload,
        original_message=original_message,
    )


@pytest.mark.asyncio
async def test_only_one_worker_can_claim_a_due_message(fake_redis, user):
    now = datetime.now(timezone.utc)
    await _enqueue("claim-once", user.id, now, "Claim once")

    first, second = await asyncio.gather(
        delayed_send._claim_due_email(fake_redis, now),
        delayed_send._claim_due_email(fake_redis, now),
    )

    assert sum(result is not None for result in (first, second)) == 1
    assert await fake_redis.get(delayed_send._status_key("claim-once")) == "claimed"


@pytest.mark.asyncio
async def test_expired_claim_is_recovered_before_external_send(fake_redis, fake_jmap_client, user):
    now = datetime.now(timezone.utc)
    await _enqueue("recover-claim", user.id, now, "Recover claim")
    claimed = await delayed_send._claim_due_email(fake_redis, now)
    assert claimed is not None

    recovered_at = now + timedelta(seconds=delayed_send.PROCESSING_LEASE_SECONDS + 1)
    sent = await delayed_send.flush_due_messages(
        now=recovered_at,
        jmap_factory=lambda _: fake_jmap_client,
    )

    assert sent == 1
    assert len(fake_jmap_client.sent_payloads) == 1
    assert await fake_redis.get(delayed_send._status_key("recover-claim")) == "sent"


@pytest.mark.asyncio
async def test_unknown_send_result_becomes_uncertain_and_is_never_retried(
    fake_redis,
    session_factory,
    user,
):
    now = datetime.now(timezone.utc)
    await _enqueue("unknown-result", user.id, now, "Unknown result")

    class UnknownResultJMAP:
        def __init__(self):
            self.calls = 0

        async def send_email(self, **payload):
            self.calls += 1
            raise TimeoutError("submission outcome is unknown")

    jmap = UnknownResultJMAP()
    first = await delayed_send.flush_due_messages(now=now, jmap_factory=lambda _: jmap)
    second = await delayed_send.flush_due_messages(
        now=now + timedelta(hours=1),
        jmap_factory=lambda _: jmap,
    )

    assert first == 0
    assert second == 0
    assert jmap.calls == 1
    assert await fake_redis.get(delayed_send._status_key("unknown-result")) == "uncertain"


@pytest.mark.asyncio
async def test_success_before_local_mark_failure_is_not_sent_twice(
    fake_redis,
    fake_jmap_client,
    user,
    monkeypatch,
):
    now = datetime.now(timezone.utc)
    await _enqueue("mark-failure", user.id, now, "Mark failure")

    async def fail_mark_sent(redis, outbox_id):
        raise RedisError("simulated crash before local sent marker")

    monkeypatch.setattr(delayed_send, "_mark_sent", fail_mark_sent)
    first = await delayed_send.flush_due_messages(
        now=now,
        jmap_factory=lambda _: fake_jmap_client,
    )
    second = await delayed_send.flush_due_messages(
        now=now + timedelta(hours=1),
        jmap_factory=lambda _: fake_jmap_client,
    )

    assert first == 0
    assert second == 0
    assert len(fake_jmap_client.sent_payloads) == 1
    assert await fake_redis.get(delayed_send._status_key("mark-failure")) == "uncertain"


@pytest.mark.asyncio
async def test_failed_item_does_not_block_other_due_messages(fake_redis, fake_jmap_client, user):
    now = datetime.now(timezone.utc)
    await _enqueue("a-missing-owner", 999_999, now, "Missing owner")
    await _enqueue("b-valid-owner", user.id, now, "Valid owner")

    sent = await delayed_send.flush_due_messages(
        now=now,
        jmap_factory=lambda _: fake_jmap_client,
    )

    assert sent == 1
    assert len(fake_jmap_client.sent_payloads) == 1
    assert await fake_redis.get(delayed_send._status_key("a-missing-owner")) == "failed"
    assert await fake_redis.get(delayed_send._status_key("b-valid-owner")) == "sent"


async def test_outbox_metrics_exposes_counts_without_payloads(fake_redis):
    await fake_redis.zadd(delayed_send.OUTBOX_SCHEDULE_KEY, {"queued-1": 1, "queued-2": 2})
    await fake_redis.zadd(delayed_send.OUTBOX_PROCESSING_KEY, {"processing-1": 3})
    await fake_redis.set(delayed_send._status_key("uncertain-1"), "uncertain")
    await fake_redis.set(delayed_send._status_key("failed-1"), "failed")
    await fake_redis.set(delayed_send._status_key("sent-1"), "sent")

    assert await delayed_send.get_outbox_metrics() == {
        "status": "healthy",
        "pending": 2,
        "processing": 1,
        "uncertain": 1,
        "failed": 1,
    }
