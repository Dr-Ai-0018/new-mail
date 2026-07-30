from __future__ import annotations

from dataclasses import dataclass

import pytest
import httpx
from sqlalchemy import select

from app.config import Settings
from app.exceptions import StalwartError
from app.models.system_config import SystemConfig
from app.models.user import CREDENTIAL_SOURCE_EXTERNAL_BIND, User
from app.security.crypto import decrypt, encrypt
from app.security.password import hash_password, verify_password
from app.services.account_reconcile import AccountReconcileService, exit_code_for
from app.services.jmap_client import JMAPClient
from tests.test_services import FakeHTTP


def _config(*, production: bool = False) -> Settings:
    return Settings(
        _env_file=None,
        kbmail_env="production" if production else "development",
        debug=False if production else True,
        database_url="postgresql+asyncpg://reader:database-sentinel@db.example.test:5432/kbmail",
        redis_url="redis://:redis-sentinel@redis.example.test:6379/7",
        stalwart_url="https://stalwart.example.test",
        mail_domain="example.test",
        secret_key="test-secret",
        jwt_secret="test-jwt-secret-at-least-32-bytes",
        aes_key="12345678901234567890123456789012",
        auto_migrate_on_startup=False if production else True,
        allow_legacy_db_bootstrap=False if production else True,
        stalwart_admin_pass="management-password",
    )


@dataclass
class FakeAdmin:
    account: dict | None = None
    domain_status: str = "verified"
    fail_management: bool = False
    mutating_calls: int = 0
    get_calls: int = 0

    async def verify_configured_domain(self) -> str:
        if self.fail_management:
            raise RuntimeError("management unavailable")
        return self.domain_status

    async def get_account(self, username: str) -> dict | None:
        self.get_calls += 1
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


def _service(session_factory, admin: FakeAdmin, *, jmap_checker=_jmap_ok, config: Settings | None = None):
    return AccountReconcileService(
        config=config or _config(),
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


@pytest.mark.asyncio
async def test_bind_admin_creates_one_external_admin_after_read_only_validation(session_factory):
    admin = FakeAdmin(account={"name": "operator"})
    checked: list[tuple[str, str]] = []

    async def jmap_checker(username: str, password: str, _config: Settings) -> None:
        checked.append((username, password))

    result = await _service(
        session_factory,
        admin,
        config=_config(production=True),
        jmap_checker=jmap_checker,
    ).bind_admin("operator", "LocalPass1", "principal-password")

    assert (result.mapping_state, result.jmap_status, result.admin_state) == (
        "linked",
        "verified",
        "ready",
    )
    assert result.credential_source == CREDENTIAL_SOURCE_EXTERNAL_BIND
    assert checked == [("operator", "principal-password")]
    assert admin.mutating_calls == 0
    async with session_factory() as session:
        user = (await session.execute(select(User).where(User.username == "operator"))).scalar_one()
        assert user.is_admin is True
        assert user.credential_source == CREDENTIAL_SOURCE_EXTERNAL_BIND
        assert verify_password("LocalPass1", user.hashed_password)
        assert decrypt(user.encrypted_app_password) == "principal-password"


@pytest.mark.asyncio
async def test_bind_admin_is_idempotent_for_the_same_external_admin(session_factory):
    admin = FakeAdmin(account={"name": "operator"})
    service = _service(session_factory, admin, config=_config(production=True))

    first = await service.bind_admin("operator", "LocalPass1", "principal-password")
    async with session_factory() as session:
        user = (await session.execute(select(User).where(User.username == "operator"))).scalar_one()
        encrypted_app_password = user.encrypted_app_password
        hashed_password = user.hashed_password

    second = await service.bind_admin("operator", "ChangedLocalPass1", "principal-password")

    assert first.admin_state == "ready"
    assert second.admin_state == "existing"
    assert admin.mutating_calls == 0
    async with session_factory() as session:
        user = (await session.execute(select(User).where(User.username == "operator"))).scalar_one()
        assert user.encrypted_app_password == encrypted_app_password
        assert user.hashed_password == hashed_password


@pytest.mark.asyncio
async def test_bind_admin_promotes_a_matching_local_user_when_no_admin_exists(session_factory):
    await _add_user(session_factory, "operator")

    result = await _service(
        session_factory,
        FakeAdmin(account={"name": "operator"}),
        config=_config(production=True),
    ).bind_admin("operator", "LocalPass1", "principal-password")

    assert result.admin_state == "ready"
    async with session_factory() as session:
        user = (await session.execute(select(User).where(User.username == "operator"))).scalar_one()
        assert user.is_admin is True
        assert user.credential_source == CREDENTIAL_SOURCE_EXTERNAL_BIND
        assert decrypt(user.encrypted_app_password) == "principal-password"


@pytest.mark.asyncio
async def test_bind_admin_rejects_a_second_administrator_without_creating_a_user(session_factory):
    existing_admin = await _add_user(session_factory, "existing")
    async with session_factory() as session:
        user = await session.get(User, existing_admin.id)
        assert user is not None
        user.is_admin = True
        await session.commit()

    result = await _service(
        session_factory,
        FakeAdmin(account={"name": "operator"}),
        config=_config(production=True),
    ).bind_admin("operator", "LocalPass1", "principal-password")

    assert (result.mapping_state, result.admin_state, exit_code_for(result)) == ("conflict", "rejected", 5)
    async with session_factory() as session:
        assert (await session.execute(select(User).where(User.username == "operator"))).scalar_one_or_none() is None


@pytest.mark.asyncio
async def test_bind_admin_rejects_missing_principal_or_failed_jmap_without_local_write(session_factory):
    missing = await _service(
        session_factory,
        FakeAdmin(),
        config=_config(production=True),
    ).bind_admin("missing", "LocalPass1", "principal-password")
    failed_jmap = await _service(
        session_factory,
        FakeAdmin(account={"name": "bad-jmap"}),
        config=_config(production=True),
        jmap_checker=_jmap_fail,
    ).bind_admin("bad-jmap", "LocalPass1", "principal-password")

    assert (missing.mapping_state, missing.admin_state, exit_code_for(missing)) == ("absent", "rejected", 5)
    assert (failed_jmap.jmap_status, failed_jmap.admin_state, exit_code_for(failed_jmap)) == ("failed", "rejected", 6)
    async with session_factory() as session:
        assert (await session.execute(select(User))).scalars().all() == []


@pytest.mark.asyncio
async def test_bind_admin_rejects_open_registration_and_management_credential_reuse(session_factory):
    config = _config(production=True)
    async with session_factory() as session:
        session.add(SystemConfig(key="registration_enabled", value=True, updated_by=None))
        await session.commit()
    open_registration = await _service(
        session_factory,
        FakeAdmin(account={"name": "operator"}),
        config=config,
    ).bind_admin("operator", "LocalPass1", "principal-password")
    reused_management = await _service(
        session_factory,
        FakeAdmin(account={"name": "operator"}),
        config=config,
    ).bind_admin("operator", "LocalPass1", "management-password")

    assert (open_registration.admin_state, exit_code_for(open_registration)) == ("rejected", 7)
    assert (reused_management.admin_state, exit_code_for(reused_management)) == ("rejected", 2)
    async with session_factory() as session:
        assert (await session.execute(select(User))).scalars().all() == []


@pytest.mark.asyncio
async def test_bind_admin_rejects_missing_interactive_credentials_before_upstream_read(session_factory):
    admin = FakeAdmin(account={"name": "operator"})

    result = await _service(
        session_factory,
        admin,
        config=_config(production=True),
    ).bind_admin("operator", "", "")

    assert (result.admin_state, exit_code_for(result)) == ("rejected", 2)
    assert admin.get_calls == 0
