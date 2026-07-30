"""Deployment preflight, inspection, and controlled first-admin binding."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Literal
from urllib.parse import urlsplit

import httpx
import redis.asyncio as aioredis
from sqlalchemy import func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import Settings, settings
from app.models.user import CREDENTIAL_SOURCE_EXTERNAL_BIND, User
from app.security.crypto import decrypt, encrypt
from app.security.password import hash_password
from app.services.admin_bootstrap import ADMIN_BOOTSTRAP_LOCK_ID
from app.services.jmap_client import JMAPClient
from app.services.stalwart_admin import StalwartAdminClient, stalwart_admin
from app.services.system_config import get_system_config_map


SCHEMA_VERSION = 2
MappingState = Literal["linked", "upstream_only", "local_only", "absent", "conflict"]
JmapStatus = Literal["verified", "failed", "not_checked"]
ServiceState = Literal["available", "unavailable", "not_applicable", "not_checked"]
AdminState = Literal["ready", "existing", "rejected"]


async def probe_redis(redis_url: str) -> None:
    client = aioredis.from_url(redis_url, decode_responses=True)
    try:
        await client.ping()
    finally:
        await client.aclose()


async def verify_jmap_read_only(username: str, app_password: str, config: Settings) -> None:
    """Verify Session, Identity and Inbox without consulting or writing Redis."""
    async with httpx.AsyncClient(timeout=30.0) as http_client:
        client = JMAPClient(
            username=username,
            app_password=app_password,
            http_client=http_client,
            session_cache_enabled=False,
        )
        identities = await client.get_identities()
        mailboxes = await client.get_mailboxes()
    if not identities:
        raise RuntimeError("JMAP Identity query returned no identities")
    if not any(mailbox.get("role") == "inbox" for mailbox in mailboxes):
        raise RuntimeError("JMAP Mailbox query returned no Inbox")


@dataclass
class ReconcileResult:
    environment: str
    targets: dict[str, Any]
    service_status: dict[str, ServiceState] = field(default_factory=dict)
    mapping_state: MappingState | None = None
    jmap_status: JmapStatus = "not_checked"
    admin_state: AdminState | None = None
    credential_source: str | None = None
    errors: list[dict[str, str]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "environment": self.environment,
            "targets": self.targets,
            "service_status": self.service_status,
            "mapping_state": self.mapping_state,
            "jmap_status": self.jmap_status,
            "admin_state": self.admin_state,
            "credential_source": self.credential_source,
            "errors": self.errors,
        }


class AccountReconcileService:
    """Keep read-only probes and the explicitly local-only bind operation injectable."""

    def __init__(
        self,
        *,
        config: Settings = settings,
        session_factory: async_sessionmaker[AsyncSession] | None = None,
        admin_client: StalwartAdminClient = stalwart_admin,
        redis_checker: Callable[[str], Awaitable[None]] = probe_redis,
        jmap_checker: Callable[[str, str, Settings], Awaitable[None]] = verify_jmap_read_only,
    ) -> None:
        self.config = config
        if session_factory is None:
            from app.database import get_session_factory

            session_factory = get_session_factory()
        self.session_factory = session_factory
        self.admin_client = admin_client
        self.redis_checker = redis_checker
        self.jmap_checker = jmap_checker

    def _targets(self) -> dict[str, Any]:
        database = make_url(self.config.database_url)
        redis = urlsplit(self.config.redis_url)
        stalwart = urlsplit(self.config.stalwart_url)
        origin = f"{stalwart.scheme}://{stalwart.hostname or ''}"
        if stalwart.port is not None:
            origin += f":{stalwart.port}"
        redis_db = redis.path.lstrip("/") or "0"
        return {
            "database": {"host": database.host or "", "database": database.database or ""},
            "redis": {"host": redis.hostname or "", "db": redis_db},
            "stalwart": {
                "origin": origin,
                "domain": self.config.mail_domain,
                "management_mode": self.config.stalwart_management_mode,
            },
        }

    @staticmethod
    def _add_error(result: ReconcileResult, component: str, code: str) -> None:
        result.errors.append({"component": component, "code": code})

    async def _probe_database(self) -> None:
        async with self.session_factory() as session:
            await session.execute(text("SELECT 1"))

    async def preflight(self) -> ReconcileResult:
        result = ReconcileResult(environment=self.config.kbmail_env, targets=self._targets())
        result.service_status["config"] = "available"
        try:
            await self._probe_database()
            result.service_status["database"] = "available"
        except Exception:
            result.service_status["database"] = "unavailable"
            self._add_error(result, "database", "unavailable")

        try:
            await self.redis_checker(self.config.redis_url)
            result.service_status["redis"] = "available"
        except Exception:
            result.service_status["redis"] = "unavailable"
            self._add_error(result, "redis", "unavailable")

        try:
            domain_status = await self.admin_client.verify_configured_domain()
            result.service_status["stalwart_management"] = "available"
            result.service_status["stalwart_domain"] = domain_status
        except Exception:
            result.service_status["stalwart_management"] = "unavailable"
            result.service_status["stalwart_domain"] = "not_checked"
            self._add_error(result, "stalwart_management", "unavailable")
        return result

    async def _find_local_user(self, username: str) -> User | None:
        async with self.session_factory() as session:
            return (await session.execute(select(User).where(User.username == username))).scalar_one_or_none()

    async def inspect(self, username: str, stalwart_username: str | None = None) -> ReconcileResult:
        result = await self.preflight()
        target = stalwart_username or username
        result.targets["account"] = {"username": username, "stalwart_username": target}

        local_user: User | None = None
        if result.service_status["database"] == "available":
            try:
                local_user = await self._find_local_user(username)
            except Exception:
                result.service_status["database"] = "unavailable"
                self._add_error(result, "database", "unavailable")

        upstream_account: dict[str, Any] | None = None
        if result.service_status["stalwart_management"] == "available":
            try:
                upstream_account = await self.admin_client.get_account(target)
            except Exception:
                result.service_status["stalwart_management"] = "unavailable"
                self._add_error(result, "stalwart_management", "unavailable")

        if result.service_status["database"] != "available" or result.service_status["stalwart_management"] != "available":
            return result

        if local_user is not None and stalwart_username is not None and local_user.stalwart_username != target:
            result.mapping_state = "conflict"
            self._add_error(result, "mapping", "explicit_stalwart_username_conflicts_with_local_mapping")
            return result
        if local_user is not None and upstream_account is not None:
            result.mapping_state = "linked"
        elif local_user is None and upstream_account is not None:
            result.mapping_state = "upstream_only"
        elif local_user is not None:
            result.mapping_state = "local_only"
            self._add_error(result, "mapping", "local_user_has_no_stalwart_principal")
        else:
            result.mapping_state = "absent"
            return result

        if result.mapping_state != "linked" or local_user is None:
            return result
        try:
            app_password = decrypt(local_user.encrypted_app_password)
        except Exception:
            result.jmap_status = "failed"
            self._add_error(result, "jmap", "credential_decrypt_failed")
            return result
        try:
            await self.jmap_checker(local_user.stalwart_username, app_password, self.config)
            result.jmap_status = "verified"
        except Exception:
            result.jmap_status = "failed"
            self._add_error(result, "jmap", "read_only_verification_failed")
        return result

    async def bind_admin(
        self,
        username: str,
        local_password: str,
        jmap_password: str,
        stalwart_username: str | None = None,
    ) -> ReconcileResult:
        """Bind an existing Principal as the only local admin without upstream writes."""
        result = await self.preflight()
        target = stalwart_username or username
        result.targets["account"] = {"username": username, "stalwart_username": target}
        result.credential_source = CREDENTIAL_SOURCE_EXTERNAL_BIND

        if not self.config.is_production:
            result.admin_state = "rejected"
            self._add_error(result, "config", "production_required")
            return result
        if not local_password or not jmap_password:
            result.admin_state = "rejected"
            self._add_error(result, "input", "local_and_jmap_credentials_required")
            return result
        if jmap_password == self.config.stalwart_admin_pass and jmap_password:
            result.admin_state = "rejected"
            self._add_error(result, "input", "jmap_credential_matches_management_credential")
            return result
        if any(
            result.service_status.get(component) != "available"
            for component in ("database", "redis", "stalwart_management")
        ):
            result.admin_state = "rejected"
            return result

        try:
            upstream_account = await self.admin_client.get_account(target)
        except Exception:
            result.service_status["stalwart_management"] = "unavailable"
            result.admin_state = "rejected"
            self._add_error(result, "stalwart_management", "unavailable")
            return result
        if upstream_account is None:
            result.mapping_state = "absent"
            result.admin_state = "rejected"
            self._add_error(result, "mapping", "upstream_principal_missing")
            return result

        try:
            await self.jmap_checker(target, jmap_password, self.config)
            result.jmap_status = "verified"
        except Exception:
            result.jmap_status = "failed"
            result.admin_state = "rejected"
            self._add_error(result, "jmap", "read_only_verification_failed")
            return result

        async with self.session_factory() as session:
            bind = session.get_bind()
            if bind.dialect.name == "postgresql":
                await session.execute(
                    text("SELECT pg_advisory_xact_lock(:lock_id)"),
                    {"lock_id": ADMIN_BOOTSTRAP_LOCK_ID},
                )

            system_config = await get_system_config_map(session, config=self.config)
            if bool(system_config["registration_enabled"]):
                result.admin_state = "rejected"
                self._add_error(result, "config", "registration_must_be_closed")
                return result

            local_user = (
                await session.execute(select(User).where(User.username == username).with_for_update())
            ).scalar_one_or_none()
            admin_count = (
                await session.execute(select(func.count()).select_from(User).where(User.is_admin.is_(True)))
            ).scalar_one()

            if local_user is not None and local_user.stalwart_username != target:
                result.mapping_state = "conflict"
                result.admin_state = "rejected"
                self._add_error(result, "mapping", "explicit_stalwart_username_conflicts_with_local_mapping")
                return result
            if local_user is not None and not local_user.is_active:
                result.mapping_state = "conflict"
                result.admin_state = "rejected"
                self._add_error(result, "mapping", "local_user_is_disabled")
                return result
            if local_user is not None and local_user.is_admin:
                if local_user.credential_source == CREDENTIAL_SOURCE_EXTERNAL_BIND:
                    result.mapping_state = "linked"
                    result.admin_state = "existing"
                    return result
                result.mapping_state = "conflict"
                result.admin_state = "rejected"
                self._add_error(result, "mapping", "existing_admin_is_not_external_bind")
                return result
            if admin_count:
                result.mapping_state = "conflict"
                result.admin_state = "rejected"
                self._add_error(result, "admin", "administrator_already_exists")
                return result

            if local_user is None:
                local_user = User(
                    username=username,
                    email=f"{username}@{self.config.mail_domain}",
                    display_name=username,
                    hashed_password=hash_password(local_password),
                    stalwart_username=target,
                    encrypted_app_password=encrypt(jmap_password),
                    credential_source=CREDENTIAL_SOURCE_EXTERNAL_BIND,
                    is_admin=True,
                    settings={},
                )
                session.add(local_user)
                result.mapping_state = "linked"
            else:
                local_user.hashed_password = hash_password(local_password)
                local_user.encrypted_app_password = encrypt(jmap_password)
                local_user.credential_source = CREDENTIAL_SOURCE_EXTERNAL_BIND
                local_user.is_admin = True
                result.mapping_state = "linked"

            await session.commit()
            result.admin_state = "ready"
        return result


def exit_code_for(result: ReconcileResult) -> int:
    if any(error["component"] == "input" for error in result.errors):
        return 2
    if any(result.service_status.get(name) == "unavailable" for name in ("database", "redis")):
        return 3
    if result.service_status.get("stalwart_management") == "unavailable":
        return 4
    if result.mapping_state in {"local_only", "conflict"}:
        return 5
    if result.jmap_status == "failed":
        return 6
    if any(error["component"] == "config" for error in result.errors):
        return 7
    if result.admin_state == "rejected":
        return 5
    return 0
