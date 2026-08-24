"""Dedicated PostgreSQL and Redis smoke tests.

These tests refuse to run against a database whose name does not clearly look
like a test database. CI provides disposable services; local runs must provide
explicit INTEGRATION_* URLs.
"""

import os
import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import pytest
from alembic.config import Config as AlembicConfig
from alembic.script import ScriptDirectory
import redis.asyncio as redis_async
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from app.services import delayed_send
from app.services.redis_rate_limit import increment_fixed_window


pytestmark = pytest.mark.integration


def expected_migration_head() -> str:
    """Ask Alembic for the head instead of hard-coding it.

    A literal revision here goes stale the moment anyone adds a migration, and it
    goes stale in CI only — the integration job is the sole place these run — so
    the failure surfaces long after the commit that caused it.
    """
    backend_root = Path(__file__).resolve().parents[2]
    config = AlembicConfig(str(backend_root / "alembic.ini"))
    config.set_main_option("script_location", str(backend_root / "alembic"))
    head = ScriptDirectory.from_config(config).get_current_head()
    assert head, "alembic reports no head revision"
    return head


def integration_database_url() -> str:
    value = os.getenv("INTEGRATION_DATABASE_URL")
    if not value:
        pytest.skip("INTEGRATION_DATABASE_URL is not configured")
    database = make_url(value).database or ""
    if "test" not in database.lower():
        pytest.fail("integration database name must contain 'test'")
    return value


def integration_redis_url() -> str:
    value = os.getenv("INTEGRATION_REDIS_URL")
    if not value:
        pytest.skip("INTEGRATION_REDIS_URL is not configured")
    return value


async def test_postgres_migrations_are_at_head() -> None:
    engine = create_async_engine(integration_database_url())
    try:
        async with engine.connect() as connection:
            revision = await connection.scalar(text("SELECT version_num FROM alembic_version"))
            tables = await connection.scalar(
                text("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = 'public'")
            )
        assert revision == expected_migration_head()
        assert int(tables or 0) > 1
    finally:
        await engine.dispose()


async def test_postgres_audit_fk_sets_user_to_null() -> None:
    engine = create_async_engine(integration_database_url())
    suffix = uuid4().hex
    try:
        async with engine.connect() as connection:
            transaction = await connection.begin()
            try:
                user_id = await connection.scalar(
                    text(
                        """
                        INSERT INTO users (
                            username, email, display_name, hashed_password,
                            stalwart_username, encrypted_app_password,
                            is_active, is_admin, created_at, updated_at,
                            settings, token_version
                        ) VALUES (
                            :username, :email, 'Integration User', 'hash',
                            :username, :encrypted, true, false, :now, :now,
                            '{}'::jsonb, 0
                        ) RETURNING id
                        """
                    ),
                    {
                        "username": f"integration-{suffix}",
                        "email": f"integration-{suffix}@example.test",
                        "encrypted": b"test",
                        "now": datetime.now(timezone.utc),
                    },
                )
                audit_id = await connection.scalar(
                    text(
                        "INSERT INTO audit_logs (user_id, action, detail, created_at) "
                        "VALUES (:user_id, 'integration.fk', '{}', :now) RETURNING id"
                    ),
                    {"user_id": user_id, "now": datetime.now(timezone.utc)},
                )
                await connection.execute(text("DELETE FROM users WHERE id = :id"), {"id": user_id})
                audit_user_id = await connection.scalar(
                    text("SELECT user_id FROM audit_logs WHERE id = :id"), {"id": audit_id}
                )
                assert audit_user_id is None
            finally:
                await transaction.rollback()
    finally:
        await engine.dispose()


async def test_redis_uses_isolated_database_and_cleans_up() -> None:
    client = redis_async.from_url(integration_redis_url(), decode_responses=True)
    key = f"kbmail:integration:{uuid4()}"
    try:
        assert await client.ping() is True
        await client.set(key, "ok", ex=30)
        assert await client.get(key) == "ok"
    finally:
        await client.delete(key)
        await client.aclose()


async def test_real_redis_rate_limit_is_atomic_and_has_ttl() -> None:
    client = redis_async.from_url(integration_redis_url(), decode_responses=True)
    key = f"kbmail:integration:rate:{uuid4()}"
    try:
        counters = await asyncio.gather(*(increment_fixed_window(client, key, 30) for _ in range(20)))
        assert sorted(item.count for item in counters) == list(range(1, 21))
        assert 0 < await client.pttl(key) <= 30_000
    finally:
        await client.delete(key)
        await client.aclose()


async def test_real_redis_allows_only_one_outbox_claim() -> None:
    client = redis_async.from_url(integration_redis_url(), decode_responses=True)
    outbox_id = f"integration-{uuid4()}"
    now = datetime.now(timezone.utc)
    item_key = delayed_send._item_key(outbox_id)
    status_key = delayed_send._status_key(outbox_id)
    payload = json.dumps({"version": 2, "state": "queued", "user_id": 1})
    try:
        await client.set(item_key, payload)
        await client.set(status_key, "queued")
        await client.zadd(delayed_send.OUTBOX_SCHEDULE_KEY, {outbox_id: now.timestamp()})

        claims = await asyncio.gather(
            delayed_send._claim_due_email(client, now),
            delayed_send._claim_due_email(client, now),
        )
        assert sum(claim is not None for claim in claims) == 1
        assert await client.get(status_key) == "claimed"
    finally:
        await client.zrem(delayed_send.OUTBOX_SCHEDULE_KEY, outbox_id)
        await client.zrem(delayed_send.OUTBOX_PROCESSING_KEY, outbox_id)
        await client.delete(item_key, status_key)
        await client.aclose()


async def test_real_redis_cancel_vs_claim_has_one_winner(monkeypatch: pytest.MonkeyPatch) -> None:
    client = redis_async.from_url(integration_redis_url(), decode_responses=True)
    monkeypatch.setattr(delayed_send, "get_redis", lambda: client)
    now = datetime.now(timezone.utc)

    try:
        for _ in range(20):
            outbox_id = f"integration-race-{uuid4()}"
            item_key = delayed_send._item_key(outbox_id)
            status_key = delayed_send._status_key(outbox_id)
            original_message = {"subject": "race-test"}
            payload = json.dumps(
                {
                    "version": 2,
                    "state": "queued",
                    "user_id": 1,
                    "send_payload": {},
                    "original_message": original_message,
                }
            )
            await client.set(item_key, payload)
            await client.set(status_key, "queued")
            await client.zadd(delayed_send.OUTBOX_SCHEDULE_KEY, {outbox_id: now.timestamp()})

            cancelled, claimed = await asyncio.gather(
                delayed_send.cancel_delayed_email(outbox_id=outbox_id, user_id=1),
                delayed_send._claim_due_email(client, now),
                return_exceptions=True,
            )

            if cancelled == original_message:
                assert claimed is None
                assert await client.get(status_key) == "cancelled"
            else:
                assert isinstance(cancelled, delayed_send.OutboxAlreadySentError)
                assert isinstance(claimed, tuple) and claimed[0] == outbox_id
                assert await client.get(status_key) == "claimed"

            await client.zrem(delayed_send.OUTBOX_SCHEDULE_KEY, outbox_id)
            await client.zrem(delayed_send.OUTBOX_PROCESSING_KEY, outbox_id)
            await client.delete(item_key, status_key)
    finally:
        await client.aclose()


async def test_real_redis_recovers_claimed_work_but_quarantines_sending_work() -> None:
    client = redis_async.from_url(integration_redis_url(), decode_responses=True)
    now = datetime.now(timezone.utc)
    claimed_id = f"integration-claimed-crash-{uuid4()}"
    sending_id = f"integration-sending-crash-{uuid4()}"

    async def seed(outbox_id: str) -> None:
        payload = json.dumps(
            {
                "version": 2,
                "state": "queued",
                "attempts": 0,
                "user_id": 1,
                "send_payload": {},
                "original_message": {"subject": "crash-test"},
            }
        )
        await client.set(delayed_send._item_key(outbox_id), payload)
        await client.set(delayed_send._status_key(outbox_id), "queued")
        await client.zadd(delayed_send.OUTBOX_SCHEDULE_KEY, {outbox_id: now.timestamp()})

    async def cleanup(outbox_id: str) -> None:
        await client.zrem(delayed_send.OUTBOX_SCHEDULE_KEY, outbox_id)
        await client.zrem(delayed_send.OUTBOX_PROCESSING_KEY, outbox_id)
        await client.delete(
            delayed_send._item_key(outbox_id),
            delayed_send._status_key(outbox_id),
        )

    try:
        # A worker that dies after claim but before the external side effect is safe
        # to requeue because no send attempt has started.
        await seed(claimed_id)
        claimed = await delayed_send._claim_due_email(client, now)
        assert claimed is not None and claimed[0] == claimed_id
        await client.zadd(
            delayed_send.OUTBOX_PROCESSING_KEY,
            {claimed_id: now.timestamp() - 1},
        )

        await delayed_send._recover_expired_processing(client, now)

        assert await client.get(delayed_send._status_key(claimed_id)) == "queued"
        assert await client.zscore(delayed_send.OUTBOX_SCHEDULE_KEY, claimed_id) is not None
        recovered_payload = json.loads(await client.get(delayed_send._item_key(claimed_id)))
        assert recovered_payload["state"] == "queued"
        assert "claim_token" not in recovered_payload

        reclaimed = await asyncio.gather(
            delayed_send._claim_due_email(client, now),
            delayed_send._claim_due_email(client, now),
        )
        assert sum(item is not None for item in reclaimed) == 1

        # Once the worker has crossed into "sending", a crash has an unknown
        # external result. Recovery must quarantine it instead of retrying.
        await seed(sending_id)
        sending_claim = await delayed_send._claim_due_email(client, now)
        assert sending_claim is not None and sending_claim[0] == sending_id
        await delayed_send._transition_to_sending(
            client,
            sending_id,
            sending_claim[1],
            now,
        )
        await client.zadd(
            delayed_send.OUTBOX_PROCESSING_KEY,
            {sending_id: now.timestamp() - 1},
        )

        await delayed_send._recover_expired_processing(client, now)

        assert await client.get(delayed_send._status_key(sending_id)) == "uncertain"
        assert await client.zscore(delayed_send.OUTBOX_SCHEDULE_KEY, sending_id) is None
        assert await client.zscore(delayed_send.OUTBOX_PROCESSING_KEY, sending_id) is None
        uncertain_payload = json.loads(await client.get(delayed_send._item_key(sending_id)))
        assert uncertain_payload["state"] == "uncertain"
        assert uncertain_payload["last_error_code"] == "worker_interrupted"

        await delayed_send._recover_expired_processing(client, now)
        assert await client.get(delayed_send._status_key(sending_id)) == "uncertain"
        assert await client.zscore(delayed_send.OUTBOX_SCHEDULE_KEY, sending_id) is None
    finally:
        await cleanup(claimed_id)
        await cleanup(sending_id)
        await client.aclose()
