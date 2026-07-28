from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path
import sys
from typing import Any

import fakeredis.aioredis
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import settings
from app.database import Base, get_db
from app.deps import get_jmap_client
from app.main import app
from app.models.audit_log import AuditLog
from app.models.system_config import SystemConfig
from app.models.user import User
from app.redis import close_redis
from app.security.crypto import encrypt
from app.services.system_config import clear_system_config_cache
from app.services.stalwart_admin import stalwart_admin
from app.security.jwt import create_access_token
from app.security.password import hash_password


class FakeJMAPClient:
    def __init__(self) -> None:
        self.mailboxes = [
            {"id": "mb-inbox", "name": "Inbox", "role": "inbox", "unreadEmails": 2, "totalEmails": 2},
            {"id": "mb-drafts", "name": "Drafts", "role": "drafts", "unreadEmails": 0, "totalEmails": 0},
            {"id": "mb-archive", "name": "Archive", "role": "archive", "unreadEmails": 0, "totalEmails": 0},
            {"id": "mb-trash", "name": "Trash", "role": "trash", "unreadEmails": 0, "totalEmails": 0},
        ]
        self.identities = [{"id": "ident-1", "email": "tester@example.com", "name": "Tester"}]
        self.emails_by_id: dict[str, dict[str, Any]] = {
            "email-1": {
                "id": "email-1",
                "threadId": "thread-1",
                "subject": "Hello",
                "from": [{"email": "boss@example.com", "name": "Boss"}],
                "to": [{"email": "tester@example.com", "name": "Tester"}],
                "cc": [],
                "bcc": [],
                "replyTo": [],
                "receivedAt": "2026-06-01T09:00:00Z",
                "sentAt": "2026-06-01T09:00:00Z",
                "preview": "Hello",
                "keywords": {"$seen": False, "$flagged": False},
                "messageId": ["msg-1"],
                "inReplyTo": [],
                "references": [],
                "mailboxIds": {"mb-inbox": True},
                "hasAttachment": False,
                "size": 123,
                "bodyStructure": None,
                "bodyValues": {},
                "textBody": [],
                "htmlBody": [],
                "attachments": [],
            },
            "email-2": {
                "id": "email-2",
                "threadId": "thread-1",
                "subject": "Re: Hello",
                "from": [{"email": "tester@example.com", "name": "Tester"}],
                "to": [{"email": "boss@example.com", "name": "Boss"}],
                "cc": [],
                "bcc": [],
                "replyTo": [],
                "receivedAt": "2026-06-01T10:00:00Z",
                "sentAt": "2026-06-01T10:00:00Z",
                "preview": "Reply",
                "keywords": {"$seen": True, "$flagged": True},
                "messageId": ["msg-2"],
                "inReplyTo": ["msg-1"],
                "references": ["msg-1"],
                "mailboxIds": {"mb-inbox": True},
                "hasAttachment": True,
                "size": 456,
                "bodyStructure": None,
                "bodyValues": {},
                "textBody": [],
                "htmlBody": [],
                "attachments": [],
            },
        }
        self.filter_rules: list[dict[str, Any]] = []
        self.sent_payloads: list[dict[str, Any]] = []
        self.saved_draft_ids: list[str] = []

    async def get_mailboxes(self) -> list[dict[str, Any]]:
        return self.mailboxes

    async def query_emails(
        self,
        mailbox_id: str | None = None,
        limit: int = 50,
        position: int = 0,
        sort_desc: bool = True,
        flagged: bool | None = None,
        unread: bool | None = None,
        has_attachment: bool | None = None,
    ) -> dict[str, Any]:
        emails = list(self.emails_by_id.values())
        if mailbox_id is not None:
            emails = [email for email in emails if email["mailboxIds"].get(mailbox_id)]
        if flagged is True:
            emails = [email for email in emails if email["keywords"].get("$flagged")]
        if flagged is False:
            emails = [email for email in emails if not email["keywords"].get("$flagged")]
        if unread is True:
            emails = [email for email in emails if not email["keywords"].get("$seen")]
        if unread is False:
            emails = [email for email in emails if email["keywords"].get("$seen")]
        if has_attachment is not None:
            emails = [email for email in emails if email["hasAttachment"] is has_attachment]
        emails.sort(key=lambda item: item["receivedAt"], reverse=sort_desc)
        return {"emails": emails[position:position + limit], "total": len(emails)}

    async def search_emails(
        self,
        query: str,
        limit: int = 50,
        mailbox_id: str | None = None,
        unread: bool | None = None,
        position: int = 0,
    ) -> dict[str, Any]:
        emails = [
            email for email in self.emails_by_id.values()
            if query.casefold() in f"{email.get('subject', '')} {email.get('preview', '')}".casefold()
        ]
        if mailbox_id is not None:
            emails = [email for email in emails if email["mailboxIds"].get(mailbox_id)]
        if unread is True:
            emails = [email for email in emails if not email["keywords"].get("$seen")]
        elif unread is False:
            emails = [email for email in emails if email["keywords"].get("$seen")]
        emails.sort(key=lambda item: item["receivedAt"], reverse=True)
        return {"emails": emails[position:position + limit], "total": len(emails)}

    async def get_email(self, email_id: str) -> dict[str, Any] | None:
        return self.emails_by_id.get(email_id)

    async def get_thread_emails(self, email_id: str) -> dict[str, Any] | None:
        email = self.emails_by_id.get(email_id)
        if not email:
            return None
        thread_id = email["threadId"]
        emails = [item for item in self.emails_by_id.values() if item["threadId"] == thread_id]
        emails.sort(key=lambda item: item["receivedAt"])
        return {"threadId": thread_id, "emails": emails}

    async def get_identities(self) -> list[dict[str, Any]]:
        return self.identities

    async def send_email(self, **payload: Any) -> dict[str, Any]:
        self.sent_payloads.append(payload)
        return {"methodResponses": [["Email/set", {"created": {"draft": {"id": "sent-1"}}}, "0"]]}

    async def save_draft(self, **payload: Any) -> str:
        draft_id = f"draft-{len(self.saved_draft_ids) + 1}"
        self.saved_draft_ids.append(draft_id)
        mailbox = await self.get_mailbox_by_role("drafts")
        self.emails_by_id[draft_id] = {
            "id": draft_id,
            "threadId": f"thread-{draft_id}",
            "subject": payload.get("subject") or "",
            "from": [],
            "to": payload.get("to") or [],
            "cc": payload.get("cc") or [],
            "bcc": payload.get("bcc") or [],
            "replyTo": [],
            "receivedAt": "2026-06-01T11:00:00Z",
            "sentAt": None,
            "preview": payload.get("text_body") or payload.get("html_body") or payload.get("subject") or "",
            "keywords": {"$draft": True},
            "messageId": [],
            "inReplyTo": [],
            "references": [],
            "mailboxIds": {mailbox["id"]: True} if mailbox else {},
            "hasAttachment": bool(payload.get("attachments")),
            "size": 0,
            "bodyStructure": None,
            "bodyValues": {},
            "textBody": [],
            "htmlBody": [],
            "attachments": payload.get("attachments") or [],
        }
        return draft_id

    @staticmethod
    def extract_sent_email_id(data: dict[str, Any]) -> str | None:
        return "sent-1"

    async def update_email(self, email_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        email = self.emails_by_id[email_id]
        self._apply_updates(email, updates)
        return {"methodResponses": [["Email/set", {"updated": {email_id: None}}, "0"]]}

    async def set_flagged(self, email_id: str, flagged: bool) -> dict[str, Any]:
        return await self.update_email(email_id, {"keywords/$flagged": True if flagged else None})

    async def archive_email(self, email_id: str) -> dict[str, Any]:
        return await self.batch_move_like_action([email_id], "mb-archive")

    async def get_mailbox_by_role(self, role: str) -> dict[str, Any] | None:
        return next((mailbox for mailbox in self.mailboxes if mailbox.get("role") == role), None)

    async def ensure_mailbox_by_role(self, role: str, name: str) -> dict[str, Any]:
        mailbox = await self.get_mailbox_by_role(role)
        if mailbox:
            return mailbox
        mailbox = {
            "id": f"mb-{role}",
            "name": name,
            "role": role,
            "unreadEmails": 0,
            "totalEmails": 0,
        }
        self.mailboxes.append(mailbox)
        return mailbox

    async def batch_update_emails(self, updates: dict[str, dict[str, Any]]) -> dict[str, Any]:
        for email_id, patch in updates.items():
            self._apply_updates(self.emails_by_id[email_id], patch)
        return {"success": len(updates), "failed": 0, "errors": None}

    async def batch_destroy_emails(self, ids: list[str]) -> dict[str, Any]:
        destroyed = 0
        for email_id in ids:
            if self.emails_by_id.pop(email_id, None) is not None:
                destroyed += 1
        return {"success": destroyed, "failed": len(ids) - destroyed, "errors": None}

    async def batch_move_like_action(self, ids: list[str], target_mailbox_id: str) -> dict[str, Any]:
        for email_id in ids:
            email = self.emails_by_id[email_id]
            email["mailboxIds"] = {target_mailbox_id: True}
        return {"success": len(ids), "failed": 0, "errors": None}

    async def delete_email(self, email_id: str) -> dict[str, Any]:
        self.emails_by_id.pop(email_id, None)
        return {"methodResponses": [["Email/set", {"destroyed": [email_id]}, "0"]]}

    async def trash_email(self, email_id: str) -> dict[str, Any]:
        return await self.batch_move_like_action([email_id], "mb-trash")

    async def list_filter_rules(self) -> list[dict[str, Any]]:
        return list(self.filter_rules)

    async def upsert_filter_rules(self, rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
        self.filter_rules = list(rules)
        return self.filter_rules

    @staticmethod
    def _apply_updates(email: dict[str, Any], updates: dict[str, Any]) -> None:
        for key, value in updates.items():
            if key == "keywords/$seen":
                if value is True:
                    email["keywords"]["$seen"] = True
                else:
                    email["keywords"]["$seen"] = False
            elif key == "keywords/$flagged":
                email["keywords"]["$flagged"] = value is True
            elif key.startswith("mailboxIds/"):
                mailbox_id = key.split("/", 1)[1]
                if value:
                    email["mailboxIds"][mailbox_id] = True
                else:
                    email["mailboxIds"].pop(mailbox_id, None)


@pytest.fixture(scope="session")
def test_db_url(tmp_path_factory: pytest.TempPathFactory) -> str:
    db_dir = tmp_path_factory.mktemp("db")
    return f"sqlite+aiosqlite:///{(Path(db_dir) / 'test.db').as_posix()}"


@pytest.fixture(scope="session")
async def test_engine(test_db_url: str):
    engine = create_async_engine(test_db_url, future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture(scope="session")
def session_factory(test_engine):
    return async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)


@pytest.fixture(autouse=True)
async def reset_db(session_factory):
    # 清进程级配置缓存，避免 rate_limit_multiplier 等跨测试污染
    clear_system_config_cache()
    async with session_factory() as session:
        for table in reversed(Base.metadata.sorted_tables):
            await session.execute(table.delete())
        await session.commit()
    yield


@pytest.fixture(autouse=True)
def anonymous_deployment_config(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch):
    """Keep tests independent from deployment-specific values in local .env."""
    if request.node.get_closest_marker("stalwart"):
        return
    monkeypatch.setattr(settings, "mail_domain", "example.test")
    monkeypatch.setattr(settings, "dev_api_error_docs_url", "https://docs.example.test/api/errors")
    monkeypatch.setattr(stalwart_admin, "mail_domain", "example.test")


@pytest.fixture(autouse=True)
async def fake_redis(monkeypatch: pytest.MonkeyPatch):
    redis_instance = fakeredis.aioredis.FakeRedis(decode_responses=True)
    import app.redis as redis_module

    redis_module.redis_client = redis_instance
    yield redis_instance
    await redis_instance.flushall()
    await close_redis()
    redis_module.redis_client = None


@pytest.fixture(autouse=True)
def override_global_session_factory(session_factory, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("app.database.async_session", session_factory)


@pytest.fixture
def fake_jmap_client() -> FakeJMAPClient:
    return FakeJMAPClient()


@pytest.fixture(autouse=True)
def dependency_overrides(session_factory, fake_jmap_client: FakeJMAPClient):
    async def override_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    async def override_jmap_client() -> FakeJMAPClient:
        return fake_jmap_client

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_jmap_client] = override_jmap_client
    yield
    app.dependency_overrides.clear()


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as test_client:
        yield test_client


@pytest.fixture
async def user(session_factory) -> User:
    async with session_factory() as session:
        user = User(
            username="testuser",
            email="testuser@example.test",
            display_name="Test User",
            hashed_password=hash_password("StrongPass1"),
            stalwart_username="testuser",
            encrypted_app_password=encrypt("app-password"),
            settings={},
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)
        return user


@pytest.fixture
async def admin_user(session_factory) -> User:
    async with session_factory() as session:
        user = User(
            username="admin",
            email="admin@example.test",
            display_name="Admin User",
            hashed_password=hash_password("StrongPass1"),
            stalwart_username="admin",
            encrypted_app_password=encrypt("app-password"),
            is_admin=True,
            settings={},
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)
        return user


@pytest.fixture
def access_token(user: User) -> str:
    return create_access_token(user.id, user.username, user.token_version)


@pytest.fixture
async def authed_client(client: AsyncClient, access_token: str) -> AsyncClient:
    client.headers["Authorization"] = f"Bearer {access_token}"
    return client


@pytest.fixture
def admin_access_token(admin_user: User) -> str:
    return create_access_token(admin_user.id, admin_user.username, admin_user.token_version)


@pytest.fixture
async def admin_authed_client(client: AsyncClient, admin_access_token: str) -> AsyncClient:
    client.headers["Authorization"] = f"Bearer {admin_access_token}"
    return client
