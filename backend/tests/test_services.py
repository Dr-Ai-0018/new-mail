from __future__ import annotations

import asyncio
import logging
from types import SimpleNamespace

import httpx
import pytest

from app import http as http_module
from app import redis as redis_module
from app.config import settings
from app.exceptions import JMAPError, StalwartError
from app.schema_guard import BASELINE_REVISION, ensure_database_schema
from app.services import audit as audit_service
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


class FakeAdminJmapContext:
    def __init__(self):
        self.calls: list[tuple[str, str, object]] = []
        self.account: dict[str, object] | None = None
        self.mailbox_password: str | None = None

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def post(self, path, json=None):
        self.calls.append(("POST", path, json))
        method_calls = (json or {}).get("methodCalls", [])
        first_name = method_calls[0][0]

        if first_name == "x:Domain/query":
            return FakeResponse({
                "methodResponses": [
                    ["x:Domain/query", {"ids": ["domain-1"]}, "c1"],
                    ["x:Domain/get", {"list": [{"id": "domain-1", "name": "example.test", "aliases": []}]}, "c2"],
                ]
            })

        if first_name == "x:Account/set" and "create" in method_calls[0][1]:
            created = method_calls[0][1]["create"]["new1"]
            self.mailbox_password = created["credentials"][0]["secret"]
            self.account = {
                "id": "acc-1",
                "name": created["name"],
                "emailAddress": f'{created["name"]}@example.test',
                "description": created["description"],
                "credentials": created["credentials"],
            }
            return FakeResponse({
                "methodResponses": [["x:Account/set", {"created": {"new1": {"id": "acc-1"}}}, "c1"]],
            })

        if first_name == "x:Account/query":
            ids = ["acc-1"] if self.account else []
            return FakeResponse({
                "methodResponses": [
                    ["x:Account/query", {"ids": ids}, "c1"],
                    ["x:Account/get", {"list": [self.account] if self.account else []}, "c2"],
                ]
            })

        if first_name == "x:Account/set" and "update" in method_calls[0][1]:
            update = next(iter(method_calls[0][1]["update"].values()))
            if self.account is not None:
                if "description" in update:
                    self.account["description"] = update["description"]
                if "credentials" in update:
                    self.account["credentials"] = update["credentials"]
                    self.mailbox_password = update["credentials"][0]["secret"]
            return FakeResponse({
                "methodResponses": [["x:Account/set", {"updated": {"acc-1": None}}, "c1"]],
            })

        if first_name == "x:Account/set" and "destroy" in method_calls[0][1]:
            self.account = None
            self.mailbox_password = None
            return FakeResponse({
                "methodResponses": [["x:Account/set", {"destroyed": ["acc-1"]}, "c1"]],
            })

        return FakeResponse({"methodResponses": []})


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
async def test_jmap_session_endpoints_stay_on_the_configured_origin():
    """A session advertises the server's public endpoints; we must not follow them.

    Stalwart hands back its public hostname, so honouring the session verbatim
    sends every call back out through the public entry point even though
    STALWART_URL already names a reachable origin.
    """
    fake_http = FakeHTTP()
    client = JMAPClient("user", "pwd", fake_http, session_cache_enabled=False)
    await client._ensure_session()

    base = settings.stalwart_url.rstrip("/")
    assert client._api_url == f"{base}/jmap/api"
    assert client._download_url == f"{base}/download/{{accountId}}/{{blobId}}"
    assert client._upload_url == f"{base}/upload/{{accountId}}"
    assert "mail.test" not in (client._api_url or "")


@pytest.mark.asyncio
async def test_jmap_session_endpoints_left_alone_when_already_local():
    fake_http = FakeHTTP()
    base = settings.stalwart_url.rstrip("/")
    fake_http.session_payload = dict(
        fake_http.session_payload, apiUrl=f"{base}/jmap/api"
    )
    client = JMAPClient("user", "pwd", fake_http, session_cache_enabled=False)
    await client._ensure_session()

    assert client._api_url == f"{base}/jmap/api"


@pytest.mark.asyncio
async def test_jmap_query_emails_omits_filter_when_unfiltered():
    client = JMAPClient("user", "pwd", FakeHTTP())
    captured_query_args: dict = {}

    async def fake_call(using, method_calls):
        captured_query_args.update(method_calls[0][1])
        return {
            "methodResponses": [
                ["Email/query", {"total": 0, "ids": []}, "0"],
                ["Email/get", {"list": []}, "1"],
            ]
        }

    client._call = fake_call

    result = await client.query_emails()

    assert result == {"emails": [], "total": 0}
    assert "filter" not in captured_query_args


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
async def test_archive_email_creates_missing_archive_mailbox():
    client = JMAPClient("user", "pwd", FakeHTTP())
    client._account_id = "acc-mail"
    calls: list[list] = []
    captured_updates: dict = {}

    async def fake_get_mailboxes():
        return [{"id": "mb-inbox", "role": "inbox"}]

    async def fake_get_email(email_id: str):
        assert email_id == "e1"
        return {"id": "e1", "mailboxIds": {"mb-inbox": True}}

    async def fake_call(using, method_calls):
        calls.append(method_calls)
        return {
            "methodResponses": [[
                "Mailbox/set",
                {
                    "created": {
                        "roleMailbox": {
                            "id": "mb-archive",
                            "name": "Archive",
                            "role": "archive",
                        }
                    }
                },
                "0",
            ]]
        }

    async def fake_update_email(email_id: str, updates: dict):
        captured_updates.update(updates)
        return {"updated": {email_id: None}}

    client.get_mailboxes = fake_get_mailboxes
    client.get_email = fake_get_email
    client._call = fake_call
    client.update_email = fake_update_email

    result = await client.archive_email("e1")

    assert result == {"updated": {"e1": None}}
    assert calls[0][0][0] == "Mailbox/set"
    assert calls[0][0][1]["create"]["roleMailbox"]["role"] == "archive"
    assert captured_updates == {
        "mailboxIds/mb-archive": True,
        "mailboxIds/mb-inbox": None,
    }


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
    client.management_mode = "auto"
    fake_context = FakeAdminJmapContext()
    monkeypatch.setattr(client, "_client", lambda: fake_context)

    created = await client.create_account("tester", "Tester")
    assert created

    fetched = await client.get_account("tester")
    assert fetched is not None
    assert fetched["name"] == "tester"
    assert fetched["description"] == "Tester"

    new_password = await client.reset_app_password("tester")
    assert new_password

    update_password_call = next(
        call for call in fake_context.calls
        if call[0] == "POST"
        and call[1] == "/api/"
        and call[2]["methodCalls"][0][0] == "x:Account/set"
        and "update" in call[2]["methodCalls"][0][1]
        and "credentials" in next(iter(call[2]["methodCalls"][0][1]["update"].values()))
    )
    assert update_password_call[0] == "POST"
    assert update_password_call[1] == "/api/"
    assert update_password_call[2]["methodCalls"][0][0] == "x:Account/set"
    assert update_password_call[2]["methodCalls"][0][1]["update"]["acc-1"]["credentials"] == [
        {"@type": "Password", "secret": new_password},
    ]

    await client.update_display_name("tester", "Renamed")
    listed = await client.list_accounts()
    assert listed == [{
        "id": "acc-1",
        "name": "tester",
        "emailAddress": "tester@example.test",
        "description": "Renamed",
        "credentials": [{"@type": "Password", "secret": new_password}],
    }]

    await client.delete_account("tester")
    assert await client.get_account("tester") is None


@pytest.mark.asyncio
async def test_stalwart_admin_verify_configured_domain_is_read_only(monkeypatch):
    client = StalwartAdminClient()
    client.management_mode = "modern"
    fake_context = FakeAdminJmapContext()
    monkeypatch.setattr(client, "_client", lambda: fake_context)

    assert await client.verify_configured_domain() == "verified"
    method_names = [call[2]["methodCalls"][0][0] for call in fake_context.calls]
    assert method_names == ["x:Domain/query"]


@pytest.mark.asyncio
async def test_stalwart_admin_falls_back_to_legacy_for_compatibility(monkeypatch):
    client = StalwartAdminClient()
    client.management_mode = "auto"
    fake_context = FakeAdminJmapContext()
    legacy_calls: list[tuple[str, str]] = []

    async def modern_fail(http_client, username: str, display_name: str) -> str:
        raise JMAPError("unsupported")

    async def legacy_create(http_client, username: str, display_name: str) -> str:
        legacy_calls.append(("create", username))
        return "legacy-password"

    monkeypatch.setattr(client, "_client", lambda: fake_context)
    monkeypatch.setattr(client, "_modern_create_account", modern_fail)
    monkeypatch.setattr(client, "_legacy_create_account", legacy_create)

    created = await client.create_account("legacy-user", "Legacy User")
    assert created == "legacy-password"
    assert legacy_calls == [("create", "legacy-user")]


@pytest.mark.asyncio
async def test_stalwart_admin_management_mode_selects_single_path(monkeypatch):
    client = StalwartAdminClient()
    fake_context = FakeAdminJmapContext()
    calls: list[str] = []

    async def modern(http_client, username: str, display_name: str) -> str:
        calls.append("modern")
        return "modern-password"

    async def legacy(http_client, username: str, display_name: str) -> str:
        calls.append("legacy")
        return "legacy-password"

    monkeypatch.setattr(client, "_client", lambda: fake_context)
    monkeypatch.setattr(client, "_modern_create_account", modern)
    monkeypatch.setattr(client, "_legacy_create_account", legacy)

    client.management_mode = "legacy"
    assert await client.create_account("legacy", "Legacy") == "legacy-password"
    assert calls == ["legacy"]

    calls.clear()
    client.management_mode = "modern"
    assert await client.create_account("modern", "Modern") == "modern-password"
    assert calls == ["modern"]


@pytest.mark.asyncio
async def test_stalwart_admin_does_not_fallback_on_non_compat_errors(monkeypatch):
    client = StalwartAdminClient()
    client.management_mode = "auto"
    fake_context = FakeAdminJmapContext()
    legacy_used = False

    async def modern_fail(http_client, username: str, display_name: str) -> str:
        raise StalwartError("timeout", status_code=502, detail={"upstream_status": 502})

    async def legacy_create(http_client, username: str, display_name: str) -> str:
        nonlocal legacy_used
        legacy_used = True
        return "legacy-password"

    monkeypatch.setattr(client, "_client", lambda: fake_context)
    monkeypatch.setattr(client, "_modern_create_account", modern_fail)
    monkeypatch.setattr(client, "_legacy_create_account", legacy_create)

    with pytest.raises(StalwartError) as exc:
        await client.create_account("broken-user", "Broken User")
    assert exc.value.detail == {"upstream_status": 502}
    assert legacy_used is False


@pytest.mark.asyncio
async def test_stalwart_admin_logs_stable_fields(monkeypatch, caplog):
    client = StalwartAdminClient()
    client.management_mode = "auto"
    fake_context = FakeAdminJmapContext()
    legacy_calls: list[tuple[str, str]] = []

    async def modern_fail(http_client, username: str, display_name: str) -> str:
        raise JMAPError("unsupported")

    async def legacy_create(http_client, username: str, display_name: str) -> str:
        legacy_calls.append(("create", username))
        return "legacy-password"

    monkeypatch.setattr(client, "_client", lambda: fake_context)
    monkeypatch.setattr(client, "_modern_create_account", modern_fail)
    monkeypatch.setattr(client, "_legacy_create_account", legacy_create)

    with caplog.at_level(logging.INFO, logger="app.services.stalwart_admin"):
        created = await client.create_account("logged-user", "Logged User")

    assert created == "legacy-password"
    messages = [record.getMessage() for record in caplog.records]
    assert any(
        "operation=create_account" in message
        and "path_mode=management_jmap" in message
        and "fallback_used=True" in message
        and "fallback_reason=management_jmap_error" in message
        and "username=logged-user" in message
        for message in messages
    )
    assert any(
        "operation=create_account" in message
        and "path_mode=legacy_principal" in message
        and "fallback_used=True" in message
        and "username=logged-user" in message
        for message in messages
    )


@pytest.mark.asyncio
async def test_safe_log_audit_swallows_failures(session_factory, monkeypatch):
    async with session_factory() as session:
        async def fake_log_audit(*args, **kwargs):
            raise RuntimeError("audit failed")

        monkeypatch.setattr(audit_service, "log_audit", fake_log_audit)

        ok = await audit_service.safe_log_audit(
            session,
            action="test.audit_failure",
            detail={"x": 1},
            commit=True,
        )
        assert ok is False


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
async def test_redis_recovers_when_service_starts_late(monkeypatch):
    attempts = 0

    class FakeRedis:
        def __init__(self, *, healthy: bool):
            self.healthy = healthy
            self.closed = False

        async def ping(self):
            if not self.healthy:
                raise ConnectionError("not ready")
            return True

        async def aclose(self):
            self.closed = True

    def make_client(*args, **kwargs):
        nonlocal attempts
        attempts += 1
        return FakeRedis(healthy=attempts >= 2)

    monkeypatch.setattr(redis_module.aioredis, "from_url", make_client)
    monkeypatch.setattr(redis_module, "REDIS_RETRY_INITIAL_SECONDS", 0.01)
    monkeypatch.setattr(redis_module, "REDIS_RETRY_MAX_SECONDS", 0.01)
    monkeypatch.setattr(redis_module, "REDIS_HEALTH_INTERVAL_SECONDS", 0.01)

    await redis_module.init_redis()
    assert redis_module.get_redis() is None
    for _ in range(20):
        if redis_module.get_redis() is not None:
            break
        await asyncio.sleep(0.01)

    assert redis_module.get_redis() is not None
    assert attempts >= 2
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
async def test_schema_guard_keeps_debug_as_the_auto_migration_switch(monkeypatch):
    import app.schema_guard as schema_guard

    monkeypatch.setattr(schema_guard, "_inspect_schema_state", lambda: asyncio.sleep(0, result=(set(), "20260531_01")))
    monkeypatch.setattr(schema_guard, "_alembic_config", lambda: object())
    monkeypatch.setattr(
        schema_guard.ScriptDirectory,
        "from_config",
        lambda config: SimpleNamespace(get_current_head=lambda: "20260601_02"),
    )
    monkeypatch.setattr(schema_guard.settings, "debug", False)
    monkeypatch.setattr(schema_guard.settings, "auto_migrate_on_startup", True)

    with pytest.raises(RuntimeError, match="alembic upgrade head"):
        await ensure_database_schema()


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
