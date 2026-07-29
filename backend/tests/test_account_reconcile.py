from __future__ import annotations

from dataclasses import dataclass

import pytest
import httpx

from app.config import Settings
from app.exceptions import StalwartError
from app.models.user import User
from app.security.crypto import encrypt
from app.security.password import hash_password
from app.services.account_reconcile import AccountReconcileService, exit_code_for
from app.services.jmap_client import JMAPClient
from tests.test_services import FakeHTTP


def _config() -> Settings:
    return Settings(
        _env_file=None,
        kbmail_env="development",
        debug=True,
        database_url="postgresql+asyncpg://reader:database-sentinel@db.example.test:5432/kbmail",
        redis_url="redis://:redis-sentinel@redis.example.test:6379/7",
        stalwart_url="https://stalwart.example.test",
        mail_domain="example.test",
        secret_key="test-secret",
        jwt_secret="test-jwt-secret-at-least-32-bytes",
        aes_key="12345678901234567890123456789012",
    )


@dataclass
class FakeAdmin:
    account: dict | None = None
    domain_status: str = "verified"
    fail_management: bool = False
    mutating_calls: int = 0

    async def verify_configured_domain(self) -> str:
        if self.fail_management:
            raise RuntimeError("management unavailable")
        return self.domain_status

    async def get_account(self, username: str) -> dict | None:
        if self.fail_management:
            raise RuntimeError("management unavailable")
        return self.account

    async def create_account(self, *args, **kwargs):
        self.mutating_calls += 1

    async def delete_account(self, *args, **kwargs):
        self.mutating_calls += 1

    async def reset_app_password(self, *args, **kwargs):
        self.mutating_calls += 1

    async def set_app_password(self, *args, **kwargs):
        self.mutating_calls += 1


class TrackingSessionFactory:
    def __init__(self, session_factory):
        self._session_factory = session_factory
        self.commit_calls = 0

    def __call__(self):
        return TrackingSession(self._session_factory(), self)


class TrackingSession:
    def __init__(self, session_context, tracker: TrackingSessionFactory):
        self._session_context = session_context
        self._tracker = tracker
        self._session = None

    async def __aenter__(self):
        self._session = await self._session_context.__aenter__()
        return self

    async def __aexit__(self, *args):
        return await self._session_context.__aexit__(*args)

    async def execute(self, *args, **kwargs):
        return await self._session.execute(*args, **kwargs)

    async def commit(self):
        self._tracker.commit_calls += 1
        return await self._session.commit()


async def _redis_ok(_: str) -> None:
    return None


async def _jmap_ok(*_) -> None:
    return None


async def _jmap_fail(*_) -> None:
    raise RuntimeError("bad mailbox credential")


async def _add_user(session_factory, username: str, stalwart_username: str | None = None) -> User:
    async with session_factory() as session:
        user = User(
            username=username,
            email=f"{username}@example.test",
            display_name=username,
            hashed_password=hash_password("StrongPass1"),
            stalwart_username=stalwart_username or username,
            encrypted_app_password=encrypt("mailbox-password"),
            settings={},
        )
        session.add(user)
        await session.commit()
        return user


def _service(session_factory, admin: FakeAdmin, *, jmap_checker=_jmap_ok):
    return AccountReconcileService(
        config=_config(),
        session_factory=session_factory,
        admin_client=admin,
        redis_checker=_redis_ok,
        jmap_checker=jmap_checker,
    )


@pytest.mark.asyncio
async def test_preflight_is_read_only_and_redacts_connection_secrets(session_factory):
    tracker = TrackingSessionFactory(session_factory)
    admin = FakeAdmin(domain_status="not_applicable")
    result = await _service(tracker, admin).preflight()
    payload = result.as_dict()

    assert payload["service_status"] == {
        "config": "available",
        "database": "available",
        "redis": "available",
        "stalwart_management": "available",
        "stalwart_domain": "not_applicable",
    }
    assert "database-sentinel" not in str(payload)
    assert "redis-sentinel" not in str(payload)
    assert tracker.commit_calls == 0
    assert admin.mutating_calls == 0


@pytest.mark.asyncio
async def test_inspect_reports_linked_and_verifies_jmap(session_factory):
    await _add_user(session_factory, "linked")
    tracker = TrackingSessionFactory(session_factory)
    admin = FakeAdmin(account={"name": "linked"})
    checked: list[tuple[str, str]] = []

    async def jmap_checker(username: str, password: str, _config: Settings) -> None:
        checked.append((username, password))

    result = await _service(tracker, admin, jmap_checker=jmap_checker).inspect("linked")

    assert result.mapping_state == "linked"
    assert result.jmap_status == "verified"
    assert checked == [("linked", "mailbox-password")]
    assert tracker.commit_calls == 0
    assert admin.mutating_calls == 0
    assert exit_code_for(result) == 0


@pytest.mark.asyncio
async def test_inspect_reports_upstream_only_local_only_and_absent(session_factory):
    upstream_only = await _service(session_factory, FakeAdmin(account={"name": "upstream"})).inspect("upstream")
    assert (upstream_only.mapping_state, upstream_only.jmap_status, exit_code_for(upstream_only)) == (
        "upstream_only",
        "not_checked",
        0,
    )

    await _add_user(session_factory, "local")
    local_only = await _service(session_factory, FakeAdmin()).inspect("local")
    assert (local_only.mapping_state, local_only.jmap_status, exit_code_for(local_only)) == (
        "local_only",
        "not_checked",
        5,
    )

    absent = await _service(session_factory, FakeAdmin()).inspect("absent")
    assert (absent.mapping_state, absent.jmap_status, exit_code_for(absent)) == ("absent", "not_checked", 0)


@pytest.mark.asyncio
async def test_inspect_reports_explicit_mapping_conflict_without_jmap(session_factory):
    await _add_user(session_factory, "local", stalwart_username="saved-name")
    result = await _service(session_factory, FakeAdmin(account={"name": "other"})).inspect(
        "local", stalwart_username="other"
    )

    assert result.mapping_state == "conflict"
    assert result.jmap_status == "not_checked"
    assert exit_code_for(result) == 5


@pytest.mark.asyncio
async def test_inspect_keeps_management_failure_distinct_from_absent(session_factory):
    result = await _service(session_factory, FakeAdmin(fail_management=True)).inspect("missing")

    assert result.mapping_state is None
    assert result.service_status["stalwart_management"] == "unavailable"
    assert exit_code_for(result) == 4


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "failure",
    [
        httpx.TimeoutException("timeout"),
        StalwartError("unauthorized", detail={"upstream_status": 401}),
        StalwartError("server failure", detail={"upstream_status": 500}),
    ],
)
async def test_inspect_keeps_management_failures_distinct_from_not_found(session_factory, failure):
    class GetFailingAdmin(FakeAdmin):
        async def get_account(self, username: str) -> dict | None:
            raise failure

    result = await _service(session_factory, GetFailingAdmin()).inspect("missing")

    assert result.mapping_state is None
    assert result.service_status["stalwart_management"] == "unavailable"
    assert exit_code_for(result) == 4


@pytest.mark.asyncio
async def test_inspect_reports_jmap_failure_without_leaking_credential(session_factory):
    await _add_user(session_factory, "linked")
    result = await _service(
        session_factory,
        FakeAdmin(account={"name": "linked"}),
        jmap_checker=_jmap_fail,
    ).inspect("linked")

    assert result.mapping_state == "linked"
    assert result.jmap_status == "failed"
    assert exit_code_for(result) == 6
    assert "mailbox-password" not in str(result.as_dict())


@pytest.mark.asyncio
async def test_inspect_jmap_disables_redis_session_cache(fake_redis):
    client = JMAPClient(
        "cached-user",
        "mailbox-password",
        FakeHTTP(),
        session_cache_enabled=False,
    )

    await client._ensure_session()

    assert await fake_redis.keys("jmap-session:*") == []
