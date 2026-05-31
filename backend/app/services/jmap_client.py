"""JMAP 客户端 — 邮件收发操作"""

from typing import Any

import httpx

from app.config import settings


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
        r = await client.get(f"{self.base_url}/jmap/session")
        r.raise_for_status()
        self._session = r.json()
        self._api_url = self._session["apiUrl"]
        self._account_id = next(iter(self._session["accounts"].keys()))

    async def _call(self, using: list[str], method_calls: list) -> dict:
        async with httpx.AsyncClient(auth=self.auth, timeout=30.0) as client:
            await self._ensure_session(client)
            payload = {
                "using": using,
                "methodCalls": method_calls,
            }
            r = await client.post(self._api_url, json=payload)
            r.raise_for_status()
            return r.json()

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
                total = resp[1].get("total", 0)
            elif resp[0] == "Email/get":
                emails = resp[1].get("list", [])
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
        text_body: str = "",
        html_body: str = "",
    ) -> dict:
        """发送邮件"""
        # 先获取 Sent 文件夹 ID
        mailboxes = await self.get_mailboxes()
        sent_id = None
        for mb in mailboxes:
            if mb.get("role") == "sent":
                sent_id = mb["id"]
                break

        body_parts = []
        body_values = {}

        if html_body:
            body_parts.append({"partId": "html", "type": "text/html"})
            body_values["html"] = {"value": html_body}
        if text_body:
            body_parts.append({"partId": "text", "type": "text/plain"})
            body_values["text"] = {"value": text_body}

        email_obj = {
            "from": [{"email": from_email}],
            "to": to,
            "subject": subject,
            "bodyValues": body_values,
        }

        # mailboxIds 必填
        if sent_id:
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
                                "rcptTo": to,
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
                total = resp[1].get("total", 0)
            elif resp[0] == "Email/get":
                emails = resp[1].get("list", [])
        return {"emails": emails, "total": total}
