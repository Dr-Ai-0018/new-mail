"""JMAP 客户端 — 邮件收发操作"""

from typing import Any

import httpx

from app.config import settings
from app.exceptions import JMAPError, StalwartError


class JMAPClient:
    """每次操作用指定用户的凭据连接 Stalwart JMAP"""

    def __init__(self, username: str, app_password: str):
        self.base_url = settings.stalwart_url.rstrip("/")
        self.auth = (username, app_password)
        self._session: dict | None = None
        self._api_url: str | None = None
        self._account_id: str | None = None

    async def _ensure_session(self, client: httpx.AsyncClient) -> None:
        if self._session:
            return
        try:
            r = await client.get(f"{self.base_url}/jmap/session")
            r.raise_for_status()
        except httpx.TimeoutException as exc:
            raise StalwartError("邮件服务器连接超时") from exc
        except httpx.ConnectError as exc:
            raise StalwartError("邮件服务器连接超时") from exc
        except httpx.HTTPStatusError as exc:
            raise JMAPError(
                "获取 JMAP 会话失败",
                detail={"upstream_status": exc.response.status_code},
            ) from exc

        self._session = r.json()
        self._api_url = self._session["apiUrl"]
        self._account_id = next(iter(self._session["accounts"].keys()))

    async def _call(self, using: list[str], method_calls: list) -> dict:
        async with httpx.AsyncClient(auth=self.auth, timeout=30.0) as client:
            await self._ensure_session(client)
            payload = {
                "using": using,
                "methodCalls": self._hydrate_account_id(method_calls),
            }
            try:
                r = await client.post(self._api_url, json=payload)
                r.raise_for_status()
            except httpx.TimeoutException as exc:
                raise StalwartError("邮件服务器连接超时") from exc
            except httpx.ConnectError as exc:
                raise StalwartError("邮件服务器连接超时") from exc
            except httpx.HTTPStatusError as exc:
                raise JMAPError(
                    "JMAP 请求失败",
                    detail={"upstream_status": exc.response.status_code},
                ) from exc

            data = r.json()
            self._raise_for_method_errors(data)
            return data

    def _hydrate_account_id(self, value: Any) -> Any:
        if isinstance(value, dict):
            hydrated = {}
            for key, item in value.items():
                if key == "accountId" and item is None:
                    hydrated[key] = self._account_id
                else:
                    hydrated[key] = self._hydrate_account_id(item)
            return hydrated
        if isinstance(value, list):
            return [self._hydrate_account_id(item) for item in value]
        return value

    def _raise_for_method_errors(self, data: dict[str, Any]) -> None:
        for response in data.get("methodResponses", []):
            method_name = response[0]
            if method_name == "error":
                raise JMAPError("JMAP 方法调用失败", detail={"response": response[1]})
            if method_name.endswith("/set"):
                error_bucket = response[1].get("notCreated") or response[1].get("notUpdated") or response[1].get("notDestroyed")
                if error_bucket:
                    raise JMAPError("JMAP 写入失败", detail={"response": response[1]})

    @staticmethod
    def extract_sent_email_id(data: dict[str, Any]) -> str | None:
        for response in data.get("methodResponses", []):
            if response[0] != "Email/set":
                continue
            created = response[1].get("created", {})
            draft = created.get("draft")
            if draft:
                return draft.get("id")
            if created:
                return next(iter(created.values())).get("id")
        return None

    @property
    def account_id(self) -> str | None:
        return self._account_id

    async def get_mailboxes(self) -> list[dict]:
        """获取邮箱文件夹列表"""
        data = await self._call(
            ["urn:ietf:params:jmap:core", "urn:ietf:params:jmap:mail"],
            [["Mailbox/get", {"accountId": self._account_id}, "0"]],
        )
        for resp in data.get("methodResponses", []):
            if resp[0] == "Mailbox/get":
                return resp[1].get("list", [])
        return []

    async def query_emails(
        self,
        mailbox_id: str,
        limit: int = 50,
        position: int = 0,
        sort_desc: bool = True,
    ) -> dict[str, Any]:
        """查询邮件列表"""
        data = await self._call(
            ["urn:ietf:params:jmap:core", "urn:ietf:params:jmap:mail"],
            [
                ["Email/query", {
                    "accountId": self._account_id,
                    "filter": {"inMailbox": mailbox_id},
                    "sort": [{"property": "receivedAt", "isAscending": not sort_desc}],
                    "calculateTotal": True,
                    "limit": limit,
                    "position": position,
                }, "0"],
                ["Email/get", {
                    "accountId": self._account_id,
                    "#ids": {"resultOf": "0", "name": "Email/query", "path": "/ids"},
                    "properties": [
                        "id", "threadId", "subject", "from", "to", "cc",
                        "receivedAt", "preview", "keywords", "hasAttachment",
                        "size",
                    ],
                }, "1"],
            ],
        )
        emails = []
        total = 0
        for resp in data.get("methodResponses", []):
            if resp[0] == "Email/query":
                total = resp[1].get("total") or len(resp[1].get("ids", []))
            elif resp[0] == "Email/get":
                emails = resp[1].get("list", [])
        if total == 0 and emails:
            total = len(emails)
        return {"emails": emails, "total": total}

    async def get_email(self, email_id: str) -> dict | None:
        """获取邮件详情"""
        data = await self._call(
            ["urn:ietf:params:jmap:core", "urn:ietf:params:jmap:mail"],
            [["Email/get", {
                "accountId": self._account_id,
                "ids": [email_id],
                "properties": [
                    "id", "threadId", "subject", "from", "to", "cc", "bcc",
                    "replyTo", "receivedAt", "sentAt", "preview", "keywords",
                    "messageId", "inReplyTo", "references",
                    "hasAttachment", "size", "bodyStructure", "bodyValues",
                    "textBody", "htmlBody", "attachments",
                ],
                "fetchAllBodyValues": True,
            }, "0"]],
        )
        for resp in data.get("methodResponses", []):
            if resp[0] == "Email/get":
                items = resp[1].get("list", [])
                return items[0] if items else None
        return None

    async def send_email(
        self,
        identity_id: str,
        from_email: str,
        to: list[dict],
        subject: str,
        cc: list[dict] | None = None,
        bcc: list[dict] | None = None,
        text_body: str = "",
        html_body: str = "",
        in_reply_to: list[str] | None = None,
        references: list[str] | None = None,
    ) -> dict:
        """发送邮件"""
        # 先获取 Sent 文件夹 ID
        mailboxes = await self.get_mailboxes()
        sent_id = None
        for mb in mailboxes:
            if mb.get("role") == "sent":
                sent_id = mb["id"]
                break
        if not sent_id:
            raise JMAPError(
                "未找到已发送文件夹",
                detail={"available_roles": [mb.get("role") for mb in mailboxes]},
            )

        body_values = {}

        if html_body:
            body_values["html"] = {"value": html_body}
        if text_body:
            body_values["text"] = {"value": text_body}

        email_obj = {
            "from": [{"email": from_email}],
            "to": to,
            "subject": subject,
            "bodyValues": body_values,
        }
        if cc:
            email_obj["cc"] = cc
        if bcc:
            email_obj["bcc"] = bcc
        if in_reply_to:
            email_obj["header:In-Reply-To:asMessageIds"] = in_reply_to
        if references:
            email_obj["header:References:asMessageIds"] = references

        # mailboxIds 必填
        email_obj["mailboxIds"] = {sent_id: True}

        if html_body:
            email_obj["htmlBody"] = [{"partId": "html", "type": "text/html"}]
            if text_body:
                email_obj["textBody"] = [{"partId": "text", "type": "text/plain"}]
        elif text_body:
            email_obj["textBody"] = [{"partId": "text", "type": "text/plain"}]

        data = await self._call(
            ["urn:ietf:params:jmap:core", "urn:ietf:params:jmap:mail", "urn:ietf:params:jmap:submission"],
            [
                ["Email/set", {
                    "accountId": self._account_id,
                    "create": {"draft": email_obj},
                }, "0"],
                ["EmailSubmission/set", {
                    "accountId": self._account_id,
                    "create": {
                        "submission": {
                            "identityId": identity_id,
                            "emailId": "#draft",
                            "envelope": {
                                "mailFrom": {"email": from_email},
                                "rcptTo": [*to, *(cc or []), *(bcc or [])],
                            },
                        },
                    },
                }, "1"],
            ],
        )
        return data

    async def update_email(self, email_id: str, updates: dict) -> dict:
        """更新邮件属性（标记已读、移动等）"""
        data = await self._call(
            ["urn:ietf:params:jmap:core", "urn:ietf:params:jmap:mail"],
            [["Email/set", {
                "accountId": self._account_id,
                "update": {email_id: updates},
            }, "0"]],
        )
        return data

    async def delete_email(self, email_id: str) -> dict:
        """永久删除邮件"""
        data = await self._call(
            ["urn:ietf:params:jmap:core", "urn:ietf:params:jmap:mail"],
            [["Email/set", {
                "accountId": self._account_id,
                "destroy": [email_id],
            }, "0"]],
        )
        return data

    async def get_identities(self) -> list[dict]:
        """获取发信身份列表"""
        data = await self._call(
            ["urn:ietf:params:jmap:core", "urn:ietf:params:jmap:submission"],
            [["Identity/get", {"accountId": self._account_id}, "0"]],
        )
        for resp in data.get("methodResponses", []):
            if resp[0] == "Identity/get":
                return resp[1].get("list", [])
        return []

    async def search_emails(self, query: str, limit: int = 50) -> dict:
        """搜索邮件"""
        data = await self._call(
            ["urn:ietf:params:jmap:core", "urn:ietf:params:jmap:mail"],
            [
                ["Email/query", {
                    "accountId": self._account_id,
                    "filter": {"text": query},
                    "sort": [{"property": "receivedAt", "isAscending": False}],
                    "calculateTotal": True,
                    "limit": limit,
                }, "0"],
                ["Email/get", {
                    "accountId": self._account_id,
                    "#ids": {"resultOf": "0", "name": "Email/query", "path": "/ids"},
                    "properties": [
                        "id", "threadId", "subject", "from", "to",
                        "receivedAt", "preview", "keywords", "hasAttachment",
                    ],
                }, "1"],
            ],
        )
        emails = []
        total = 0
        for resp in data.get("methodResponses", []):
            if resp[0] == "Email/query":
                total = resp[1].get("total") or len(resp[1].get("ids", []))
            elif resp[0] == "Email/get":
                emails = resp[1].get("list", [])
        if total == 0 and emails:
            total = len(emails)
        return {"emails": emails, "total": total}
