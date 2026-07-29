"""Stalwart 管理客户端。

优先使用官方当前推荐的管理 JMAP 对象模型（`x:Account/*`），
在目标服务器尚未支持这套管理接口时，再回退到 legacy `/api/principal`。
"""

from __future__ import annotations

import logging
import secrets
from typing import Any, Awaitable, Callable, TypeVar

import httpx

from app.config import settings
from app.exceptions import JMAPError, StalwartError
from app.logging_utils import format_log_fields

MANAGEMENT_USING = [
    "urn:ietf:params:jmap:core",
    "urn:stalwart:jmap",
]
logger = logging.getLogger(__name__)
T = TypeVar("T")


class StalwartAdminClient:
    def __init__(self):
        self.base_url = settings.stalwart_url.rstrip("/")
        self.auth = (settings.stalwart_admin_user, settings.stalwart_admin_pass)
        self.mail_domain = settings.mail_domain
        self.management_mode = settings.stalwart_management_mode

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=self.base_url,
            auth=self.auth,
            timeout=30.0,
        )

    @staticmethod
    def _raise_stalwart_error(exc: Exception, message: str) -> None:
        if isinstance(exc, (httpx.TimeoutException, httpx.ConnectError)):
            raise StalwartError("邮件服务器连接超时") from exc
        if isinstance(exc, httpx.HTTPStatusError):
            raise StalwartError(
                message,
                detail={"upstream_status": exc.response.status_code},
            ) from exc
        raise exc

    @staticmethod
    def _should_fallback(exc: Exception) -> bool:
        if isinstance(exc, JMAPError):
            return True
        if isinstance(exc, StalwartError):
            upstream_status = (exc.detail or {}).get("upstream_status")
            return upstream_status in {400, 404, 405, 422, 501}
        return False

    @staticmethod
    def _fallback_reason(exc: Exception) -> str:
        if isinstance(exc, JMAPError):
            return "management_jmap_error"
        if isinstance(exc, StalwartError):
            upstream_status = (exc.detail or {}).get("upstream_status")
            if upstream_status is not None:
                return f"upstream_status_{upstream_status}"
            return "stalwart_error"
        return type(exc).__name__

    async def _run_with_fallback(
        self,
        operation: str,
        username: str | None,
        modern_call: Callable[[httpx.AsyncClient], Awaitable[T]],
        legacy_call: Callable[[httpx.AsyncClient], Awaitable[T]],
    ) -> T:
        async with self._client() as client:
            if self.management_mode == "legacy":
                result = await legacy_call(client)
                logger.info(
                    "stalwart_admin %s",
                    format_log_fields(
                        operation=operation,
                        path_mode="legacy_principal",
                        configured_mode="legacy",
                        username=username,
                    ),
                )
                return result
            if self.management_mode == "modern":
                result = await modern_call(client)
                logger.info(
                    "stalwart_admin %s",
                    format_log_fields(
                        operation=operation,
                        path_mode="management_jmap",
                        configured_mode="modern",
                        username=username,
                    ),
                )
                return result
            try:
                result = await modern_call(client)
                logger.info(
                    "stalwart_admin %s",
                    format_log_fields(
                        operation=operation,
                        path_mode="management_jmap",
                        username=username,
                    ),
                )
                return result
            except Exception as exc:
                if not self._should_fallback(exc):
                    logger.warning(
                        "stalwart_admin %s",
                        format_log_fields(
                            operation=operation,
                            path_mode="management_jmap",
                            fallback_used=False,
                            fallback_reason=self._fallback_reason(exc),
                            username=username,
                        ),
                        exc_info=True,
                    )
                    raise
                logger.warning(
                    "stalwart_admin %s",
                    format_log_fields(
                        operation=operation,
                        path_mode="management_jmap",
                        fallback_used=True,
                        fallback_reason=self._fallback_reason(exc),
                        fallback_target="legacy_principal",
                        username=username,
                    ),
                    exc_info=True,
                )
                result = await legacy_call(client)
                logger.info(
                    "stalwart_admin %s",
                    format_log_fields(
                        operation=operation,
                        path_mode="legacy_principal",
                        fallback_used=True,
                        username=username,
                    ),
                )
                return result

    async def _jmap_call(self, client: httpx.AsyncClient, method_calls: list[list[Any]]) -> dict[str, Any]:
        try:
            # 结尾斜杠必须保留:上游 nginx 会把 /api 301 到 /api/,而 301 不在
            # _should_fallback 名单里,会导致永远无法回退到 legacy_principal
            response = await client.post("/api/", json={
                "using": MANAGEMENT_USING,
                "methodCalls": method_calls,
            })
            response.raise_for_status()
        except Exception as exc:
            self._raise_stalwart_error(exc, "调用 Stalwart 管理 JMAP 失败")

        payload = response.json()
        for method_name, body, _ in payload.get("methodResponses", []):
            if method_name == "error":
                raise JMAPError("Stalwart 管理 JMAP 方法失败", detail={"response": body})
            if method_name.endswith("/set"):
                error_bucket = body.get("notCreated") or body.get("notUpdated") or body.get("notDestroyed")
                if error_bucket:
                    raise JMAPError("Stalwart 管理 JMAP 写入失败", detail={"response": body})
        return payload

    @staticmethod
    def _find_method_response(payload: dict[str, Any], method_name: str, call_id: str) -> dict[str, Any] | None:
        for response_name, body, response_call_id in payload.get("methodResponses", []):
            if response_name == method_name and response_call_id == call_id:
                return body
        return None

    async def _resolve_domain(self, client: httpx.AsyncClient) -> dict[str, Any]:
        payload = await self._jmap_call(client, [
            ["x:Domain/query", {"filter": {"text": self.mail_domain}, "limit": 20}, "c1"],
            ["x:Domain/get", {
                "#ids": {"resultOf": "c1", "name": "x:Domain/query", "path": "/ids"},
                "properties": ["id", "name", "aliases"],
            }, "c2"],
        ])
        domains = (self._find_method_response(payload, "x:Domain/get", "c2") or {}).get("list", [])
        for domain in domains:
            aliases = domain.get("aliases") or []
            if domain.get("name") == self.mail_domain or self.mail_domain in aliases:
                return domain
        raise StalwartError("未找到配置的邮箱域名", status_code=500, detail={"mail_domain": self.mail_domain})

    async def _query_account(self, client: httpx.AsyncClient, username: str) -> dict[str, Any] | None:
        domain = await self._resolve_domain(client)
        payload = await self._jmap_call(client, [
            ["x:Account/query", {
                "filter": {"name": username, "domainId": domain["id"]},
                "limit": 2,
            }, "c1"],
            ["x:Account/get", {
                "#ids": {"resultOf": "c1", "name": "x:Account/query", "path": "/ids"},
                "properties": ["id", "name", "emailAddress", "description", "credentials"],
            }, "c2"],
        ])
        accounts = (self._find_method_response(payload, "x:Account/get", "c2") or {}).get("list", [])
        if not accounts:
            return None
        for account in accounts:
            if account.get("name") == username:
                return account
        return accounts[0]

    async def _modern_create_account(self, client: httpx.AsyncClient, username: str, display_name: str) -> str:
        mailbox_password = secrets.token_urlsafe(32)
        domain = await self._resolve_domain(client)
        await self._jmap_call(client, [[
            "x:Account/set",
            {
                "create": {
                    "new1": {
                        "@type": "User",
                        "name": username,
                        "domainId": domain["id"],
                        "description": display_name,
                        "credentials": [
                            {"@type": "Password", "secret": mailbox_password},
                        ],
                        "memberGroupIds": [],
                        "aliases": [],
                        "quotas": {},
                        "permissions": {"@type": "Inherit"},
                        "roles": {"@type": "User"},
                        "encryptionAtRest": {"@type": "Disabled"},
                    }
                }
            },
            "c1",
        ]])
        return mailbox_password

    async def _modern_delete_account(self, client: httpx.AsyncClient, username: str) -> None:
        account = await self._query_account(client, username)
        if not account:
            raise StalwartError("邮箱账户不存在", status_code=404, detail={"username": username})
        await self._jmap_call(client, [[
            "x:Account/set",
            {"destroy": [account["id"]]},
            "c1",
        ]])

    async def _modern_get_account(self, client: httpx.AsyncClient, username: str) -> dict[str, Any] | None:
        return await self._query_account(client, username)

    async def _modern_reset_mailbox_password(self, client: httpx.AsyncClient, username: str) -> str:
        mailbox_password = secrets.token_urlsafe(32)
        await self._modern_set_mailbox_password(client, username, mailbox_password)
        return mailbox_password

    async def _modern_set_mailbox_password(
        self,
        client: httpx.AsyncClient,
        username: str,
        mailbox_password: str,
    ) -> None:
        account = await self._query_account(client, username)
        if not account:
            raise StalwartError("邮箱账户不存在", status_code=404, detail={"username": username})
        await self._jmap_call(client, [[
            "x:Account/set",
            {
                "update": {
                    account["id"]: {
                        "credentials": [
                            {"@type": "Password", "secret": mailbox_password},
                        ]
                    }
                }
            },
            "c1",
        ]])

    async def _modern_update_display_name(self, client: httpx.AsyncClient, username: str, display_name: str) -> None:
        account = await self._query_account(client, username)
        if not account:
            raise StalwartError("邮箱账户不存在", status_code=404, detail={"username": username})
        await self._jmap_call(client, [[
            "x:Account/set",
            {
                "update": {
                    account["id"]: {
                        "description": display_name,
                    }
                }
            },
            "c1",
        ]])

    async def _modern_list_accounts(self, client: httpx.AsyncClient) -> list[dict[str, Any]]:
        payload = await self._jmap_call(client, [
            ["x:Account/query", {"filter": {}, "limit": 500}, "c1"],
            ["x:Account/get", {
                "#ids": {"resultOf": "c1", "name": "x:Account/query", "path": "/ids"},
                "properties": ["id", "name", "emailAddress", "description"],
            }, "c2"],
        ])
        return (self._find_method_response(payload, "x:Account/get", "c2") or {}).get("list", [])

    async def _legacy_create_account(self, client: httpx.AsyncClient, username: str, display_name: str) -> str:
        mailbox_password = secrets.token_urlsafe(32)
        email = f"{username}@{self.mail_domain}"
        try:
            response = await client.post("/api/principal", json={
                "type": "individual",
                "name": username,
                "description": display_name,
                "emails": [email],
                "secrets": [mailbox_password],
                "roles": ["user"],
            })
            response.raise_for_status()
        except Exception as exc:
            self._raise_stalwart_error(exc, "创建邮箱账户失败")
        return mailbox_password

    async def _legacy_delete_account(self, client: httpx.AsyncClient, username: str) -> None:
        try:
            response = await client.delete(f"/api/principal/{username}")
            response.raise_for_status()
        except Exception as exc:
            self._raise_stalwart_error(exc, "删除邮箱账户失败")

    async def _legacy_get_account(self, client: httpx.AsyncClient, username: str) -> dict[str, Any] | None:
        try:
            response = await client.get(f"/api/principal/{username}")
            if response.status_code == 404:
                return None
            response.raise_for_status()
            return response.json().get("data")
        except Exception as exc:
            self._raise_stalwart_error(exc, "查询邮箱账户失败")

    async def _legacy_reset_mailbox_password(self, client: httpx.AsyncClient, username: str) -> str:
        mailbox_password = secrets.token_urlsafe(32)
        await self._legacy_set_mailbox_password(client, username, mailbox_password)
        return mailbox_password

    async def _legacy_set_mailbox_password(
        self,
        client: httpx.AsyncClient,
        username: str,
        mailbox_password: str,
    ) -> None:
        try:
            response = await client.patch(f"/api/principal/{username}", json=[
                {"action": "set", "field": "secrets", "value": [mailbox_password]},
            ])
            response.raise_for_status()
        except Exception as exc:
            self._raise_stalwart_error(exc, "重置 app-password 失败")

    async def _legacy_update_display_name(self, client: httpx.AsyncClient, username: str, display_name: str) -> None:
        try:
            response = await client.patch(f"/api/principal/{username}", json=[
                {"action": "set", "field": "description", "value": display_name},
            ])
            response.raise_for_status()
        except Exception as exc:
            self._raise_stalwart_error(exc, "更新邮箱账户资料失败")

    async def _legacy_list_accounts(self, client: httpx.AsyncClient) -> list[dict[str, Any]]:
        try:
            response = await client.get("/api/principal")
            response.raise_for_status()
            return response.json().get("data", {}).get("items", [])
        except Exception as exc:
            self._raise_stalwart_error(exc, "获取账户列表失败")

    async def _modern_verify_configured_domain(self, client: httpx.AsyncClient) -> str:
        await self._resolve_domain(client)
        return "verified"

    async def _legacy_verify_configured_domain(self, client: httpx.AsyncClient) -> str:
        # Legacy principal APIs cannot query x:Domain. A management read still
        # proves the legacy control plane is reachable without claiming domain proof.
        await self._legacy_list_accounts(client)
        return "not_applicable"

    async def create_account(self, username: str, display_name: str) -> str:
        return await self._run_with_fallback(
            "create_account",
            username,
            lambda client: self._modern_create_account(client, username, display_name),
            lambda client: self._legacy_create_account(client, username, display_name),
        )

    async def delete_account(self, username: str) -> None:
        await self._run_with_fallback(
            "delete_account",
            username,
            lambda client: self._modern_delete_account(client, username),
            lambda client: self._legacy_delete_account(client, username),
        )

    async def get_account(self, username: str) -> dict[str, Any] | None:
        return await self._run_with_fallback(
            "get_account",
            username,
            lambda client: self._modern_get_account(client, username),
            lambda client: self._legacy_get_account(client, username),
        )

    async def reset_app_password(self, username: str) -> str:
        return await self._run_with_fallback(
            "reset_app_password",
            username,
            lambda client: self._modern_reset_mailbox_password(client, username),
            lambda client: self._legacy_reset_mailbox_password(client, username),
        )

    async def set_app_password(self, username: str, mailbox_password: str) -> None:
        await self._run_with_fallback(
            "set_app_password",
            username,
            lambda client: self._modern_set_mailbox_password(client, username, mailbox_password),
            lambda client: self._legacy_set_mailbox_password(client, username, mailbox_password),
        )

    async def update_display_name(self, username: str, display_name: str) -> None:
        await self._run_with_fallback(
            "update_display_name",
            username,
            lambda client: self._modern_update_display_name(client, username, display_name),
            lambda client: self._legacy_update_display_name(client, username, display_name),
        )

    async def list_accounts(self) -> list[dict]:
        return await self._run_with_fallback(
            "list_accounts",
            None,
            self._modern_list_accounts,
            self._legacy_list_accounts,
        )

    async def verify_configured_domain(self) -> str:
        """Read-only management/domain check used by deployment preflight."""
        return await self._run_with_fallback(
            "verify_configured_domain",
            None,
            self._modern_verify_configured_domain,
            self._legacy_verify_configured_domain,
        )


stalwart_admin = StalwartAdminClient()
