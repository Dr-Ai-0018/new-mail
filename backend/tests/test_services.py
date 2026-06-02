from __future__ import annotations

import asyncio
from types import SimpleNamespace

import httpx
import pytest

from app import http as http_module
from app import redis as redis_module
from app.exceptions import JMAPError, StalwartError
from app.schema_guard import BASELINE_REVISION, ensure_database_schema
from app.services.jmap_client import JMAPClient
from app.services.stalwart_admin import StalwartAdminClient


class FakeResponse:
    def __init__(self, payload=None, status_code: int = 200):
        self._payload = payload or {}
        self.status_code = status_code
        self.headers = {"Content-Type": "application/octet-stream"}

    def raise_for_status(self):
        if self.status_code >= 400:
            request = httpx.Request("GET", "https://example.test")
            response = httpx.Response(self.status_code, request=request)
            raise httpx.HTTPStatusError("boom", request=request, response=response)

    def json(self):
        return self._payload

    async def aclose(self):
        return None

    async def aiter_bytes(self):
        yield b"data"


class FakeHTTP:
    def __init__(self, session_payload=None):
        self.session_payload = session_payload or {
            "apiUrl": "https://mail.test/jmap/api",
            "accounts": {"acc-mail": {}},
            "primaryAccounts": {
                "urn:ietf:params:jmap:mail": "acc-mail",
                "urn:ietf:params:jmap:sieve": "acc-sieve",
            },
            "downloadUrl": "https://mail.test/download/{accountId}/{blobId}",
            "uploadUrl": "https://mail.test/upload/{accountId}",
        }
        self.calls: list[tuple[str, str]] = []
        self.next_post_payload: dict | None = None
        self.stream_response = FakeResponse()

    async def get(self, url, auth=None):
        self.calls.append(("GET", url))
        return FakeResponse(self.session_payload)

    async def post(self, url, json=None, auth=None, content=None, headers=None):
        self.calls.append(("POST", url))
        payload = self.next_post_payload or {"methodResponses": []}
        return FakeResponse(payload)

    def build_request(self, method, url, headers=None):
        return (method, url, headers)

    async def send(self, request, stream=False, follow_redirects=False):
        self.calls.append(("SEND", request[1]))
        return self.stream_response


class FakeAdminClientContext:
    def __init__(self, responses: list[FakeResponse]):
        self.responses = responses
        self.calls: list[tuple[str, str, object]] = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def post(self, path, json=None):
        self.calls.append(("POST", path, json))
        return self.responses.pop(0)

    async def delete(self, path):
        self.calls.append(("DELETE", path, None))
        return self.responses.pop(0)

    async def get(self, path):
        self.calls.append(("GET", path, None))
        return self.responses.pop(0)

    async def patch(self, path, json=None):
        self.calls.append(("PATCH", path, json))
        return self.responses.pop(0)


@pytest.mark.asyncio
async def test_jmap_client_core_queries_and_thread_flow(fake_redis):
    fake_http = FakeHTTP()
    fake_http.next_post_payload = {
        "methodResponses": [
            ["Mailbox/get", {"list": [{"id": "mb-inbox", "role": "inbox"}]}, "0"],
        ]
    }
    client = JMAPClient("user", "pwd", fake_http)
    assert await client.get_mailboxes() == [{"id": "mb-inbox", "role": "inbox"}]

    async def fake_call(using, method_calls):
        name = method_calls[0][0]
        if name == "Email/query":
            return {
                "methodResponses": [
                    ["Email/query", {"total": 2, "ids": ["e1", "e2"]}, "0"],
                    ["Email/get", {"list": [{"id": "e1"}, {"id": "e2"}]}, "1"],
                ]
            }
        if name == "Email/get" and len(method_calls) == 1:
            return {
                "methodResponses": [[
                    "Email/get",
                    {"list": [{"id": "e1", "threadId": "t1", "mailboxIds": {"mb-inbox": True}}]},
                    "0",
                ]]
            }
        return {
            "methodResponses": [
                ["Email/get", {"list": [{"threadId": "t1"}]}, "0"],
                ["Thread/get", {"list": [{"emailIds": ["e1", "e2"]}]}, "1"],
                ["Email/get", {"list": [
                    {"id": "e2", "threadId": "t1", "receivedAt": "2026-06-01T10:00:00Z"},
                    {"id": "e1", "threadId": "t1", "receivedAt": "2026-06-01T09:00:00Z"},
                ]}, "2"],
            ]
        }

    client._call = fake_call
    queried = await client.query_emails(mailbox_id="mb-inbox", flagged=True, unread=True, has_attachment=True)
    assert queried["total"] == 2
    detailed = await client.get_email("e1")
    assert detailed["id"] == "e1"
    thread = await client.get_thread_emails("e1")
    assert [item["id"] for item in thread["emails"]] == ["e1", "e2"]


@pytest.mark.asyncio
async def test_jmap_client_send_upload_download_and_batch_helpers():
    fake_http = FakeHTTP()
    client = JMAPClient("user", "pwd", fake_http)
    client._api_url = "https://mail.test/jmap/api"
    client._account_id = "acc-mail"
    client._sieve_account_id = "acc-sieve"
    client._session = {}
    client._upload_url = "https://mail.test/upload/{accountId}"
    client._download_url = "https://mail.test/download/{accountId}/{blobId}"

    async def fake_get_mailboxes():
        return [
            {"id": "mb-sent", "role": "sent"},
            {"id": "mb-archive", "role": "archive"},
            {"id": "mb-trash", "role": "trash"},
        ]

    async def fake_call(using, method_calls):
        if method_calls[0][0] == "Email/set" and "create" in method_calls[0][1]:
            return {"methodResponses": [["Email/set", {"created": {"draft": {"id": "sent-1"}}}, "0"]]}
        if method_calls[0][0] == "Email/set" and "update" in method_calls[0][1]:
            return {"methodResponses": [["Email/set", {"updated": {"e1": None}}, "0"]]}
        if method_calls[0][0] == "Email/set" and "destroy" in method_calls[0][1]:
            return {"methodResponses": [["Email/set", {"destroyed": ["e1"]}, "0"]]}
        if method_calls[0][0] == "Email/get":
            return {"methodResponses": [["Email/get", {"list": [{"id": "e1", "mailboxIds": {"mb-inbox": True}}]}, "0"]]}
        return {"methodResponses": []}

    client.get_mailboxes = fake_get_mailboxes
    client._call = fake_call

    send_result = await client.send_email(
        identity_id="ident-1",
        from_email="tester@example.com",
        to=[{"email": "friend@example.com"}],
        subject="Hello",
        text_body="Hi",
        attachments=[{"blobId": "blob-1", "name": "report.pdf", "type": "application/pdf"}],
    )
    assert client.extract_sent_email_id(send_result) == "sent-1"

    fake_http.next_post_payload = {"blobId": "blob-1", "type": "application/pdf", "size": 123}
    upload = await client.upload_blob("report.pdf", "application/pdf", b"pdf")
    assert upload["blobId"] == "blob-1"

    download = await client.download_blob("blob-1", "report.pdf")
    assert isinstance(download, FakeResponse)

    batch = await client.batch_update_emails({"e1": {"keywords/$seen": True}})
    assert batch["success"] == 1
    destroyed = await client.batch_destroy_emails(["e1"])
    assert destroyed["success"] == 1
    moved = await client.batch_move_like_action(["e1"], "mb-archive")
    assert moved["success"] == 1
    archived = await client.archive_email("e1")
    assert archived["methodResponses"][0][0] == "Email/set"
    assert await client.get_mailbox_by_role("trash") == {"id": "mb-trash", "role": "trash"}


@pytest.mark.asyncio
async def test_jmap_filter_rule_roundtrip_and_validation():
    client = JMAPClient("user", "pwd", FakeHTTP())
    script = client._compile_filter_rules([{
        "id": "rule-1",
        "name": "Boss Mail",
        "conditions": [{"field": "from", "operator": "contains", "value": "boss@example.com"}],
        "actions": [{"type": "move", "value": "Archive"}, {"type": "markRead"}],
        "enabled": True,
        "priority": 10,
    }])
    extracted = client._extract_filter_rules(script)
    assert extracted[0]["name"] == "Boss Mail"

    async def fake_get_filter_script():
        return {"id": "script-1", "blobId": "blob-1", "name": "KB Mail Filters", "isActive": True}

    async def fake_get_blob_contents(blob_id: str):
        return script

    updated_rules = []

    async def fake_upload_blob(filename: str, content_type: str, content: bytes):
        return {"blobId": "blob-uploaded", "size": len(content), "type": content_type}

    async def fake_call(using, method_calls):
        updated_rules.append(method_calls)
        return {"methodResponses": [["SieveScript/set", {"updated": {"script-1": None}}, "0"]]}

    client._get_filter_script = fake_get_filter_script
    client._get_blob_contents = fake_get_blob_contents
    client.upload_blob = fake_upload_blob
    client._call = fake_call
    listed = await client.list_filter_rules()
    assert listed[0]["id"] == "rule-1"
    stored = await client.upsert_filter_rules(listed)
    assert stored[0]["id"] == "rule-1"
    assert updated_rules


@pytest.mark.asyncio
async def test_jmap_client_error_paths(monkeypatch, fake_redis):
    client = JMAPClient("user", "pwd", FakeHTTP())

    await fake_redis.set(client._session_cache_key, "not-json")
    assert await client._load_cached_session() is False
    await fake_redis.delete(client._session_cache_key)

    request = httpx.Request("GET", "https://mail.test/jmap/session")
    timeout = httpx.TimeoutException("boom", request=request)
    connect = httpx.ConnectError("boom", request=request)
    status_error = httpx.HTTPStatusError(
        "boom",
        request=request,
        response=httpx.Response(502, request=request),
    )

    class RaisingHTTP:
        async def get(self, url, auth=None):
            raise timeout

    client_timeout = JMAPClient("user", "pwd", RaisingHTTP())
    with pytest.raises(StalwartError):
        await client_timeout._ensure_session()

    class RaisingPostHTTP(FakeHTTP):
        async def post(self, url, json=None, auth=None, content=None, headers=None):
            raise connect

    client_connect = JMAPClient("user", "pwd", RaisingPostHTTP())
    client_connect._api_url = "https://mail.test/jmap/api"
    client_connect._session = {}
    with pytest.raises(StalwartError):
        await client_connect._call(["urn:ietf:params:jmap:mail"], [])

    class StatusHTTP(FakeHTTP):
        async def get(self, url, auth=None):
            raise status_error

    client_status = JMAPClient("user", "pwd", StatusHTTP())
    async def always_miss_cache():
        return False

    client_status._load_cached_session = always_miss_cache
    with pytest.raises(JMAPError):
        await client_status._ensure_session()

    with pytest.raises(JMAPError):
        client._raise_for_method_errors({"methodResponses": [["error", {"type": "serverFail"}, "0"]]})
    with pytest.raises(JMAPError):
        client._raise_for_method_errors({"methodResponses": [["Email/set", {"notUpdated": {"e1": {"type": "forbidden"}}}, "0"]]})

    summary = client._summarize_set_result({
        "methodResponses": [["Email/set", {
            "updated": {"e1": None},
            "destroyed": ["e2"],
            "notUpdated": {"e3": {"type": "forbidden"}},
            "notDestroyed": {"e4": {"type": "serverFail"}},
        }, "0"]],
    })
    assert summary == {
        "success": 2,
        "failed": 2,
        "errors": ["e3: forbidden", "e4: serverFail"],
    }


@pytest.mark.asyncio
async def test_upload_blob_distinguishes_timeout_and_connect_errors():
    request = httpx.Request("POST", "https://mail.test/upload/acc-mail")
    timeout = httpx.TimeoutException("boom", request=request)
    connect = httpx.ConnectError("boom", request=request)

    class TimeoutHTTP(FakeHTTP):
        async def post(self, url, json=None, auth=None, content=None, headers=None):
            raise timeout

    class ConnectHTTP(FakeHTTP):
        async def post(self, url, json=None, auth=None, content=None, headers=None):
            raise connect

    timeout_client = JMAPClient("user", "pwd", TimeoutHTTP())
    timeout_client._api_url = "https://mail.test/jmap/api"
    timeout_client._account_id = "acc-mail"
    timeout_client._session = {}
    timeout_client._upload_url = "https://mail.test/upload/{accountId}"

    with pytest.raises(StalwartError, match="附件上传超时"):
        await timeout_client.upload_blob("report.pdf", "application/pdf", b"pdf")

    connect_client = JMAPClient("user", "pwd", ConnectHTTP())
    connect_client._api_url = "https://mail.test/jmap/api"
    connect_client._account_id = "acc-mail"
    connect_client._session = {}
    connect_client._upload_url = "https://mail.test/upload/{accountId}"

    with pytest.raises(StalwartError, match="附件上传连接失败"):
        await connect_client.upload_blob("report.pdf", "application/pdf", b"pdf")


@pytest.mark.asyncio
async def test_stalwart_admin_methods(monkeypatch):
    client = StalwartAdminClient()
    fake_context = FakeAdminClientContext([
        FakeResponse({}, 200),
        FakeResponse({}, 200),
        FakeResponse({"data": {"name": "tester"}}, 200),
        FakeResponse({}, 200),
        FakeResponse({}, 200),
        FakeResponse({"data": {"items": [{"name": "tester"}]}}, 200),
    ])
    monkeypatch.setattr(client, "_client", lambda: fake_context)

    created = await client.create_account("tester", "Tester")
    assert created
    await client.delete_account("tester")
    assert await client.get_account("tester") == {"name": "tester"}
    new_password = await client.reset_app_password("tester")
    assert new_password
    await client.update_display_name("tester", "Renamed")
    assert await client.list_accounts() == [{"name": "tester"}]


@pytest.mark.asyncio
async def test_http_and_redis_helpers(monkeypatch):
    await http_module.init_http_client()
    assert http_module.get_http_client() is not None
    await http_module.close_http_client()

    class FakeRedis:
        async def ping(self):
            return True
        async def aclose(self):
            return None

    monkeypatch.setattr(redis_module.aioredis, "from_url", lambda *args, **kwargs: FakeRedis())
    await redis_module.init_redis()
    assert redis_module.get_redis() is not None
    await redis_module.close_redis()


@pytest.mark.asyncio
async def test_schema_guard_bootstrap_and_upgrade(monkeypatch):
    import app.schema_guard as schema_guard

    commands: list[str] = []

    monkeypatch.setattr(schema_guard, "_inspect_schema_state", lambda: asyncio.sleep(0, result=({"users"}, None)))
    monkeypatch.setattr(schema_guard, "_is_legacy_users_schema", lambda: asyncio.sleep(0, result=True))
    monkeypatch.setattr(schema_guard, "_run_alembic", lambda fn: asyncio.sleep(0, result=commands.append("run")))
    monkeypatch.setattr(schema_guard, "_alembic_config", lambda: object())
    monkeypatch.setattr(
        schema_guard.ScriptDirectory,
        "from_config",
        lambda config: SimpleNamespace(get_current_head=lambda: "20260601_02"),
    )

    await ensure_database_schema()
    assert commands == ["run", "run"]


@pytest.mark.asyncio
async def test_schema_guard_noop_and_fail_fast(monkeypatch):
    import app.schema_guard as schema_guard

    monkeypatch.setattr(schema_guard, "_inspect_schema_state", lambda: asyncio.sleep(0, result=(set(), "20260601_02")))
    monkeypatch.setattr(schema_guard, "_alembic_config", lambda: object())
    monkeypatch.setattr(
        schema_guard.ScriptDirectory,
        "from_config",
        lambda config: SimpleNamespace(get_current_head=lambda: "20260601_02"),
    )
    await ensure_database_schema()

    original_debug = schema_guard.settings.debug
    original_auto = schema_guard.settings.auto_migrate_on_startup
    schema_guard.settings.debug = True
    schema_guard.settings.auto_migrate_on_startup = False
    monkeypatch.setattr(schema_guard, "_inspect_schema_state", lambda: asyncio.sleep(0, result=(set(), "20260531_01")))
    with pytest.raises(RuntimeError):
        await ensure_database_schema()
    schema_guard.settings.debug = original_debug
    schema_guard.settings.auto_migrate_on_startup = original_auto


@pytest.mark.asyncio
async def test_schema_guard_raises_when_legacy_bootstrap_disallowed(monkeypatch):
    import app.schema_guard as schema_guard

    original_debug = schema_guard.settings.debug
    original_bootstrap = schema_guard.settings.allow_legacy_db_bootstrap
    schema_guard.settings.debug = False
    schema_guard.settings.allow_legacy_db_bootstrap = False
    monkeypatch.setattr(schema_guard, "_inspect_schema_state", lambda: asyncio.sleep(0, result=({"users"}, None)))
    monkeypatch.setattr(schema_guard, "_alembic_config", lambda: object())
    monkeypatch.setattr(
        schema_guard.ScriptDirectory,
        "from_config",
        lambda config: SimpleNamespace(get_current_head=lambda: "20260601_02"),
    )

    with pytest.raises(RuntimeError):
        await ensure_database_schema()

    schema_guard.settings.debug = original_debug
    schema_guard.settings.allow_legacy_db_bootstrap = original_bootstrap
