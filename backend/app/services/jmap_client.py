"""JMAP 客户端 — 邮件收发操作"""

import base64
import json
import logging
from typing import Any
from urllib.parse import quote, urlsplit, urlunsplit
from uuid import uuid4

import httpx
from redis.exceptions import RedisError

from app.config import settings
from app.exceptions import JMAPError, StalwartError
from app.redis import get_redis

logger = logging.getLogger(__name__)
JMAP_SESSION_TTL_SECONDS = 300
KBMAIL_FILTER_SCRIPT_NAME = "KB Mail Filters"
KBMAIL_FILTER_METADATA_PREFIX = "# KBMAIL_FILTERS "


class JMAPClient:
    """每次操作用指定用户的凭据连接 Stalwart JMAP"""

    def __init__(
        self,
        username: str,
        app_password: str,
        http_client: httpx.AsyncClient,
        *,
        session_cache_enabled: bool = True,
    ):
        self.base_url = settings.stalwart_url.rstrip("/")
        self.username = username
        self.auth = (username, app_password)
        self._http = http_client
        self._session_cache_enabled = session_cache_enabled
        self._session: dict | None = None
        self._api_url: str | None = None
        self._account_id: str | None = None
        self._sieve_account_id: str | None = None
        self._download_url: str | None = None
        self._upload_url: str | None = None

    @property
    def _session_cache_key(self) -> str:
        return f"jmap-session:{self.username}"

    def _rebase(self, url: str | None) -> str | None:
        """Keep JMAP traffic on the origin STALWART_URL names.

        A JMAP session advertises the server's own public endpoints. Stalwart
        therefore hands back its public hostname, and following it would send
        every call from here back out through the public entry and in again,
        even though the session itself was fetched over the private network.
        Keep the path the server chose and put it back on our origin.
        """
        if not url:
            return url
        base = urlsplit(self.base_url)
        parts = urlsplit(url)
        if (parts.scheme, parts.netloc) == (base.scheme, base.netloc):
            return url
        return urlunsplit(
            (base.scheme, base.netloc, parts.path, parts.query, parts.fragment)
        )

    def _apply_session(self, session_data: dict[str, Any]) -> None:
        self._session = session_data
        self._api_url = self._rebase(session_data["apiUrl"])
        primary_accounts = session_data.get("primaryAccounts", {})
        self._account_id = (
            primary_accounts.get("urn:ietf:params:jmap:mail")
            or next(iter(session_data["accounts"].keys()))
        )
        self._sieve_account_id = (
            primary_accounts.get("urn:ietf:params:jmap:sieve")
            or self._account_id
        )
        self._download_url = self._rebase(session_data.get("downloadUrl"))
        self._upload_url = self._rebase(session_data.get("uploadUrl"))
        logger.info(
            "JMAP session endpoints resolved username=%s api_url=%s upload_url=%s download_url=%s",
            self.username,
            self._api_url,
            self._upload_url,
            self._download_url,
        )

    async def _load_cached_session(self) -> bool:
        redis_client = get_redis()
        if redis_client is None:
            return False
        try:
            cached = await redis_client.get(self._session_cache_key)
            if not cached:
                return False
            self._apply_session(json.loads(cached))
            return True
        except (RedisError, ValueError, KeyError, TypeError):
            logger.exception("Failed to load cached JMAP session for %s", self.username)
            return False

    async def _store_session_cache(self, session_data: dict[str, Any]) -> None:
        redis_client = get_redis()
        if redis_client is None:
            return
        try:
            await redis_client.set(
                self._session_cache_key,
                json.dumps(session_data),
                ex=JMAP_SESSION_TTL_SECONDS,
            )
        except RedisError:
            logger.exception("Failed to store cached JMAP session for %s", self.username)

    async def _ensure_session(self) -> None:
        if self._session:
            return
        if self._session_cache_enabled and await self._load_cached_session():
            return
        try:
            r = await self._http.get(f"{self.base_url}/jmap/session", auth=self.auth)
            r.raise_for_status()
        except httpx.TimeoutException as exc:
            logger.warning(
                "JMAP session request timed out username=%s session_url=%s",
                self.username,
                f"{self.base_url}/jmap/session",
                exc_info=True,
            )
            raise StalwartError("邮件服务器连接超时") from exc
        except httpx.ConnectError as exc:
            logger.warning(
                "JMAP session request connect failed username=%s session_url=%s",
                self.username,
                f"{self.base_url}/jmap/session",
                exc_info=True,
            )
            raise StalwartError("邮件服务器连接超时") from exc
        except httpx.HTTPStatusError as exc:
            logger.warning(
                "JMAP session request failed username=%s session_url=%s upstream_status=%s response_text=%s",
                self.username,
                f"{self.base_url}/jmap/session",
                exc.response.status_code,
                exc.response.text[:500],
            )
            raise JMAPError(
                "获取 JMAP 会话失败",
                detail={"upstream_status": exc.response.status_code},
            ) from exc

        session_data = r.json()
        self._apply_session(session_data)
        if self._session_cache_enabled:
            await self._store_session_cache(session_data)

    async def _call(self, using: list[str], method_calls: list) -> dict:
        await self._ensure_session()
        payload = {
            "using": using,
            "methodCalls": self._hydrate_account_id(method_calls),
        }
        try:
            r = await self._http.post(self._api_url, json=payload, auth=self.auth)
            r.raise_for_status()
        except httpx.TimeoutException as exc:
            logger.warning(
                "JMAP API request timed out username=%s api_url=%s method_calls=%s",
                self.username,
                self._api_url,
                [call[0] for call in method_calls],
                exc_info=True,
            )
            raise StalwartError("邮件服务器连接超时") from exc
        except httpx.ConnectError as exc:
            logger.warning(
                "JMAP API request connect failed username=%s api_url=%s method_calls=%s",
                self.username,
                self._api_url,
                [call[0] for call in method_calls],
                exc_info=True,
            )
            raise StalwartError("邮件服务器连接超时") from exc
        except httpx.HTTPStatusError as exc:
            logger.warning(
                "JMAP API request failed username=%s api_url=%s method_calls=%s upstream_status=%s response_text=%s",
                self.username,
                self._api_url,
                [call[0] for call in method_calls],
                exc.response.status_code,
                exc.response.text[:500],
            )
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
    def _summarize_set_result(data: dict[str, Any]) -> dict[str, Any]:
        success = 0
        failed = 0
        errors: list[str] = []
        for response in data.get("methodResponses", []):
            if not response[0].endswith("/set"):
                continue
            payload = response[1]
            success += len(payload.get("updated", {}))
            success += len(payload.get("destroyed", []))
            failed += len(payload.get("notUpdated", {}))
            failed += len(payload.get("notDestroyed", {}))
            for error_bucket in (payload.get("notUpdated", {}), payload.get("notDestroyed", {})):
                for email_id, detail in error_bucket.items():
                    errors.append(f"{email_id}: {detail.get('type', 'unknown')}")
        return {"success": success, "failed": failed, "errors": errors or None}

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

    @staticmethod
    def _sanitize_header_value(value: str) -> str:
        return "".join(char for char in value if char not in "\r\n" and ord(char) >= 32)

    @classmethod
    def build_content_disposition(cls, filename: str) -> str:
        sanitized = cls._sanitize_header_value(filename) or "attachment.bin"
        ascii_fallback = sanitized.encode("ascii", "ignore").decode("ascii") or "attachment.bin"
        ascii_fallback = ascii_fallback.replace("\\", "_").replace('"', "_")
        return (
            f'attachment; filename="{ascii_fallback}"; '
            f"filename*=UTF-8''{quote(sanitized, safe='')}"
        )

    def _resolve_url_template(self, template: str, **variables: str) -> str:
        url = template
        for key, value in variables.items():
            url = url.replace(f"{{{key}}}", quote(value, safe=""))
        return url

    def _basic_auth_headers(self) -> dict[str, str]:
        credentials = f"{self.auth[0]}:{self.auth[1]}".encode("utf-8")
        token = base64.b64encode(credentials).decode("ascii")
        return {"Authorization": f"Basic {token}"}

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
        mailbox_id: str | None = None,
        limit: int = 50,
        position: int = 0,
        sort_desc: bool = True,
        flagged: bool | None = None,
        unread: bool | None = None,
        has_attachment: bool | None = None,
    ) -> dict[str, Any]:
        """查询邮件列表"""
        filter_conditions: list[dict[str, Any]] = []
        if mailbox_id:
            filter_conditions.append({"inMailbox": mailbox_id})
        if flagged is True:
            filter_conditions.append({"hasKeyword": "$flagged"})
        elif flagged is False:
            filter_conditions.append({"notKeyword": "$flagged"})
        if unread is True:
            filter_conditions.append({"notKeyword": "$seen"})
        elif unread is False:
            filter_conditions.append({"hasKeyword": "$seen"})
        if has_attachment is not None:
            filter_conditions.append({"hasAttachment": has_attachment})

        query_filter: dict[str, Any] | None
        if len(filter_conditions) > 1:
            query_filter = {"operator": "AND", "conditions": filter_conditions}
        elif filter_conditions:
            query_filter = filter_conditions[0]
        else:
            query_filter = None

        # Stalwart 的解析器不接受 "filter": null(400 notRequest),
        # 无过滤条件时必须整个省略 filter 字段
        query_args: dict[str, Any] = {
            "accountId": self._account_id,
            "sort": [{"property": "receivedAt", "isAscending": not sort_desc}],
            "calculateTotal": True,
            "limit": limit,
            "position": position,
        }
        if query_filter is not None:
            query_args["filter"] = query_filter

        data = await self._call(
            ["urn:ietf:params:jmap:core", "urn:ietf:params:jmap:mail"],
            [
                ["Email/query", query_args, "0"],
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
                    "messageId", "inReplyTo", "references", "mailboxIds",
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

    async def get_thread_emails(self, email_id: str) -> dict[str, Any] | None:
        """获取某封邮件所属线程的所有邮件"""
        data = await self._call(
            ["urn:ietf:params:jmap:core", "urn:ietf:params:jmap:mail"],
            [
                ["Email/get", {
                    "accountId": self._account_id,
                    "ids": [email_id],
                    "properties": ["threadId"],
                }, "0"],
                ["Thread/get", {
                    "accountId": self._account_id,
                    "#ids": {
                        "resultOf": "0",
                        "name": "Email/get",
                        "path": "/list/*/threadId",
                    },
                }, "1"],
                ["Email/get", {
                    "accountId": self._account_id,
                    "#ids": {
                        "resultOf": "1",
                        "name": "Thread/get",
                        "path": "/list/*/emailIds",
                    },
                    "properties": [
                        "id", "threadId", "subject", "from", "to", "cc", "bcc",
                        "replyTo", "receivedAt", "sentAt", "preview", "keywords",
                        "messageId", "inReplyTo", "references", "mailboxIds",
                        "hasAttachment", "size", "bodyStructure", "bodyValues",
                        "textBody", "htmlBody", "attachments",
                    ],
                    "fetchAllBodyValues": True,
                }, "2"],
            ],
        )

        thread_id = None
        emails: list[dict[str, Any]] = []
        for resp in data.get("methodResponses", []):
            if resp[0] == "Email/get" and resp[2] == "0":
                items = resp[1].get("list", [])
                if not items:
                    return None
                thread_id = items[0].get("threadId")
            elif resp[0] == "Email/get" and resp[2] == "2":
                emails = resp[1].get("list", [])
        if thread_id is None:
            return None
        emails.sort(key=lambda item: item.get("receivedAt") or "")
        return {"threadId": thread_id, "emails": emails}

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
        attachments: list[dict] | None = None,
    ) -> dict:
        """发送邮件"""
        sent_id = await self._require_mailbox_role("sent", "已发送")
        email_obj = self._build_email_object(
            to=to,
            subject=subject,
            text_body=text_body,
            html_body=html_body,
            attachments=attachments,
            mailbox_id=sent_id,
            cc=cc,
            bcc=bcc,
            from_email=from_email,
            in_reply_to=in_reply_to,
            references=references,
        )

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

    async def save_draft(
        self,
        to: list[dict] | None = None,
        subject: str = "",
        cc: list[dict] | None = None,
        bcc: list[dict] | None = None,
        text_body: str = "",
        html_body: str = "",
        attachments: list[dict] | None = None,
    ) -> str:
        drafts_id = await self._require_mailbox_role("drafts", "草稿")
        email_obj = self._build_email_object(
            to=to or [],
            subject=subject,
            text_body=text_body,
            html_body=html_body,
            attachments=attachments,
            mailbox_id=drafts_id,
            cc=cc,
            bcc=bcc,
            keywords={"$draft": True},
        )
        data = await self._call(
            ["urn:ietf:params:jmap:core", "urn:ietf:params:jmap:mail"],
            [[
                "Email/set",
                {
                    "accountId": self._account_id,
                    "create": {"draft": email_obj},
                },
                "0",
            ]],
        )
        draft_id = self.extract_sent_email_id(data)
        if not draft_id:
            raise JMAPError("保存草稿失败", detail={"response": data})
        return draft_id

    async def _require_mailbox_role(self, role: str, label: str) -> str:
        mailboxes = await self.get_mailboxes()
        for mailbox in mailboxes:
            if mailbox.get("role") == role:
                return mailbox["id"]
        raise JMAPError(
            f"未找到{label}文件夹",
            detail={"available_roles": [mailbox.get("role") for mailbox in mailboxes]},
        )

    def _build_email_object(
        self,
        *,
        to: list[dict],
        subject: str,
        text_body: str,
        html_body: str,
        attachments: list[dict] | None,
        mailbox_id: str,
        cc: list[dict] | None = None,
        bcc: list[dict] | None = None,
        from_email: str | None = None,
        in_reply_to: list[str] | None = None,
        references: list[str] | None = None,
        keywords: dict[str, bool] | None = None,
    ) -> dict[str, Any]:
        body_values = {}
        body_structure = None
        if attachments:
            body_structure = self._build_body_structure(
                text_body=text_body,
                html_body=html_body,
                attachments=attachments,
                body_values=body_values,
            )
        else:
            if html_body:
                body_values["html"] = {"value": html_body}
            if text_body:
                body_values["text"] = {"value": text_body}

        email_obj: dict[str, Any] = {
            "from": [{"email": from_email}],
            "to": to,
            "subject": subject,
        }
        if from_email is None:
            email_obj.pop("from")
        if body_structure:
            email_obj["bodyStructure"] = body_structure
            email_obj["bodyValues"] = body_values
        else:
            email_obj["bodyValues"] = body_values
        if cc:
            email_obj["cc"] = cc
        if bcc:
            email_obj["bcc"] = bcc
        if in_reply_to:
            email_obj["header:In-Reply-To:asMessageIds"] = in_reply_to
        if references:
            email_obj["header:References:asMessageIds"] = references

        email_obj["mailboxIds"] = {mailbox_id: True}
        if keywords:
            email_obj["keywords"] = keywords

        if not body_structure and html_body:
            email_obj["htmlBody"] = [{"partId": "html", "type": "text/html"}]
            if text_body:
                email_obj["textBody"] = [{"partId": "text", "type": "text/plain"}]
        elif not body_structure and text_body:
            email_obj["textBody"] = [{"partId": "text", "type": "text/plain"}]
        return email_obj

    def _build_body_structure(
        self,
        text_body: str,
        html_body: str,
        attachments: list[dict],
        body_values: dict[str, dict[str, str]],
    ) -> dict[str, Any]:
        part_counter = 0

        def next_part_id(prefix: str) -> str:
            nonlocal part_counter
            part_counter += 1
            return f"{prefix}{part_counter}"

        body_parts: list[dict[str, Any]] = []
        if text_body:
            text_part_id = next_part_id("text")
            body_values[text_part_id] = {"value": text_body}
            body_parts.append({"partId": text_part_id, "type": "text/plain"})
        if html_body:
            html_part_id = next_part_id("html")
            body_values[html_part_id] = {"value": html_body}
            body_parts.append({"partId": html_part_id, "type": "text/html"})

        if len(body_parts) > 1:
            inline_body: dict[str, Any] = {
                "type": "multipart/alternative",
                "subParts": body_parts,
            }
        elif body_parts:
            inline_body = body_parts[0]
        else:
            empty_part_id = next_part_id("text")
            body_values[empty_part_id] = {"value": ""}
            inline_body = {"partId": empty_part_id, "type": "text/plain"}

        attachment_parts = [{
            "blobId": attachment["blobId"],
            "type": attachment.get("type") or "application/octet-stream",
            "name": attachment["name"],
            "disposition": "attachment",
        } for attachment in attachments]

        if attachment_parts:
            return {
                "type": "multipart/mixed",
                "subParts": [inline_body, *attachment_parts],
            }
        return inline_body

    async def upload_blob(
        self,
        filename: str,
        content_type: str,
        content: bytes,
    ) -> dict[str, Any]:
        await self._ensure_session()
        if not self._upload_url or not self._account_id:
            raise JMAPError("JMAP 会话缺少上传地址")
        safe_filename = self._sanitize_header_value(filename) or "attachment.bin"
        upload_url = self._resolve_url_template(
            self._upload_url,
            accountId=self._account_id,
        )
        logger.info(
            "JMAP upload target resolved username=%s api_url=%s upload_url_template=%s resolved_upload_url=%s content_type=%s content_bytes=%s",
            self.username,
            self._api_url,
            self._upload_url,
            upload_url,
            content_type,
            len(content),
        )
        try:
            response = await self._http.post(
                upload_url,
                content=content,
                auth=self.auth,
                headers={
                    "Content-Type": content_type,
                    "Content-Disposition": self.build_content_disposition(safe_filename),
                },
            )
            response.raise_for_status()
        except httpx.TimeoutException as exc:
            logger.warning(
                "JMAP upload timed out username=%s api_url=%s resolved_upload_url=%s content_type=%s content_bytes=%s",
                self.username,
                self._api_url,
                upload_url,
                content_type,
                len(content),
                exc_info=True,
            )
            raise StalwartError("附件上传超时，请检查 uploadUrl 或反向代理超时配置") from exc
        except httpx.ConnectError as exc:
            logger.warning(
                "JMAP upload connect failed username=%s api_url=%s resolved_upload_url=%s content_type=%s content_bytes=%s",
                self.username,
                self._api_url,
                upload_url,
                content_type,
                len(content),
                exc_info=True,
            )
            raise StalwartError("附件上传连接失败，请检查 uploadUrl 地址或端口配置") from exc
        except httpx.HTTPStatusError as exc:
            logger.warning(
                "JMAP upload request failed username=%s api_url=%s resolved_upload_url=%s upstream_status=%s response_text=%s",
                self.username,
                self._api_url,
                upload_url,
                exc.response.status_code,
                exc.response.text[:500],
            )
            raise JMAPError(
                "附件上传失败",
                detail={"upstream_status": exc.response.status_code},
            ) from exc
        return response.json()

    async def download_blob(
        self,
        blob_id: str,
        name: str,
        content_type: str = "application/octet-stream",
    ) -> httpx.Response:
        try:
            await self._ensure_session()
            if not self._download_url or not self._account_id:
                raise JMAPError("JMAP 会话缺少下载地址")
            download_url = self._resolve_url_template(
                self._download_url,
                accountId=self._account_id,
                blobId=blob_id,
                type=content_type,
                name=name,
            )
            request = self._http.build_request(
                "GET",
                download_url,
                headers=self._basic_auth_headers(),
            )
            response = await self._http.send(request, stream=True, follow_redirects=True)
            response.raise_for_status()
            return response
        except Exception:
            raise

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

    async def batch_update_emails(self, updates: dict[str, dict[str, Any]]) -> dict:
        """批量更新邮件属性"""
        if not updates:
            return {"success": 0, "failed": 0, "errors": []}
        data = await self._call(
            ["urn:ietf:params:jmap:core", "urn:ietf:params:jmap:mail"],
            [["Email/set", {
                "accountId": self._account_id,
                "update": updates,
            }, "0"]],
        )
        return self._summarize_set_result(data)

    async def batch_destroy_emails(self, ids: list[str]) -> dict:
        """批量永久删除邮件"""
        if not ids:
            return {"success": 0, "failed": 0, "errors": []}
        data = await self._call(
            ["urn:ietf:params:jmap:core", "urn:ietf:params:jmap:mail"],
            [["Email/set", {
                "accountId": self._account_id,
                "destroy": ids,
            }, "0"]],
        )
        return self._summarize_set_result(data)

    async def set_flagged(self, email_id: str, flagged: bool) -> dict:
        """标记或取消收藏邮件"""
        return await self.update_email(email_id, {"keywords/$flagged": True if flagged else None})

    async def archive_email(self, email_id: str) -> dict:
        """移动邮件到归档文件夹"""
        archive_mailbox = await self.ensure_mailbox_by_role("archive", "Archive")
        return await self._move_email_to_mailbox(email_id, archive_mailbox["id"])

    async def trash_email(self, email_id: str) -> dict:
        """Move an email to Trash without permanently destroying it."""
        trash_mailbox = await self.get_mailbox_by_role("trash")
        if not trash_mailbox:
            raise JMAPError("未找到垃圾桶", detail={"role": "trash"})
        return await self._move_email_to_mailbox(email_id, trash_mailbox["id"])

    async def _move_email_to_mailbox(self, email_id: str, target_mailbox_id: str) -> dict:
        email = await self.get_email(email_id)
        if not email:
            raise JMAPError("邮件不存在", detail={"email_id": email_id}, status_code=404)

        mailbox_ids: dict[str, bool] = email.get("mailboxIds") or {}
        updates = {f"mailboxIds/{target_mailbox_id}": True}
        for mailbox_id, enabled in mailbox_ids.items():
            if enabled and mailbox_id != target_mailbox_id:
                updates[f"mailboxIds/{mailbox_id}"] = None

        return await self.update_email(email_id, updates)

    async def batch_move_like_action(self, ids: list[str], target_mailbox_id: str) -> dict[str, Any]:
        """批量移动/归档/移入垃圾箱"""
        if not ids:
            return {"success": 0, "failed": 0, "errors": []}
        data = await self._call(
            ["urn:ietf:params:jmap:core", "urn:ietf:params:jmap:mail"],
            [["Email/get", {
                "accountId": self._account_id,
                "ids": ids,
                "properties": ["mailboxIds"],
            }, "0"]],
        )
        emails: list[dict[str, Any]] = []
        for resp in data.get("methodResponses", []):
            if resp[0] == "Email/get":
                emails = resp[1].get("list", [])
                break

        updates: dict[str, dict[str, Any]] = {}
        for email in emails:
            mailbox_ids: dict[str, bool] = email.get("mailboxIds") or {}
            email_updates = {f"mailboxIds/{target_mailbox_id}": True}
            for mailbox_id, enabled in mailbox_ids.items():
                if enabled and mailbox_id != target_mailbox_id:
                    email_updates[f"mailboxIds/{mailbox_id}"] = None
            updates[email["id"]] = email_updates

        return await self.batch_update_emails(updates)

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

    async def get_mailbox_by_role(self, role: str) -> dict[str, Any] | None:
        mailboxes = await self.get_mailboxes()
        for mailbox in mailboxes:
            if mailbox.get("role") == role:
                return mailbox
        return None

    async def ensure_mailbox_by_role(self, role: str, name: str) -> dict[str, Any]:
        """Return a role mailbox, creating it when the upstream account lacks one."""
        existing = await self.get_mailbox_by_role(role)
        if existing:
            return existing

        data = await self._call(
            ["urn:ietf:params:jmap:core", "urn:ietf:params:jmap:mail"],
            [[
                "Mailbox/set",
                {
                    "accountId": self._account_id,
                    "create": {
                        "roleMailbox": {
                            "name": name,
                            "role": role,
                            "isSubscribed": True,
                        }
                    },
                },
                "0",
            ]],
        )
        for response in data.get("methodResponses", []):
            if response[0] != "Mailbox/set":
                continue
            created = response[1].get("created", {}).get("roleMailbox")
            if created and created.get("id"):
                return created

        # A concurrent request may have created the unique role mailbox first.
        existing = await self.get_mailbox_by_role(role)
        if existing:
            return existing
        raise JMAPError(
            f"无法创建 {name} 文件夹",
            detail={"role": role},
        )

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

    async def search_emails(
        self,
        query: str,
        limit: int = 50,
        mailbox_id: str | None = None,
        unread: bool | None = None,
        position: int = 0,
    ) -> dict:
        """搜索邮件"""
        conditions: list[dict[str, Any]] = [{"text": query}]
        if mailbox_id:
            conditions.append({"inMailbox": mailbox_id})
        if unread is True:
            conditions.append({"notKeyword": "$seen"})
        elif unread is False:
            conditions.append({"hasKeyword": "$seen"})
        query_filter = conditions[0] if len(conditions) == 1 else {
            "operator": "AND",
            "conditions": conditions,
        }
        data = await self._call(
            ["urn:ietf:params:jmap:core", "urn:ietf:params:jmap:mail"],
            [
                ["Email/query", {
                    "accountId": self._account_id,
                    "filter": query_filter,
                    "sort": [{"property": "receivedAt", "isAscending": False}],
                    "calculateTotal": True,
                    "limit": limit,
                    "position": position,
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

    @staticmethod
    def _sieve_string(value: str) -> str:
        return value.replace("\\", "\\\\").replace('"', '\\"')

    @classmethod
    def _compile_filter_rules(cls, rules: list[dict[str, Any]]) -> str:
        metadata = json.dumps({"version": 1, "rules": rules}, ensure_ascii=False, separators=(",", ":"))
        required_capabilities: set[str] = set()
        lines = [f"{KBMAIL_FILTER_METADATA_PREFIX}{metadata}"]
        enabled_rules = sorted((rule for rule in rules if rule.get("enabled", True)), key=lambda item: (item.get("priority", 100), item.get("name", "")))

        if not enabled_rules:
            lines.append("keep;")
            return "\n".join(lines)

        for rule in enabled_rules:
            tests: list[str] = []
            for condition in rule.get("conditions", []):
                field = condition["field"]
                operator = condition["operator"]
                value = cls._sieve_string(condition["value"])
                match_type = ":contains" if operator == "contains" else ":is"
                if field in {"from", "to", "cc", "bcc"}:
                    tests.append(f'address {match_type} "{field}" "{value}"')
                elif field == "subject":
                    tests.append(f'header {match_type} "subject" "{value}"')
                else:
                    raise ValueError(f"不支持的过滤字段: {field}")

            if not tests:
                tests.append("true")

            action_lines: list[str] = []
            for action in rule.get("actions", []):
                action_type = action["type"]
                action_value = action.get("value")
                if action_type == "move":
                    if not action_value:
                        raise ValueError("move 动作缺少目标文件夹")
                    required_capabilities.add("fileinto")
                    action_lines.append(f'fileinto "{cls._sieve_string(action_value)}";')
                elif action_type == "discard":
                    action_lines.append("discard;")
                elif action_type == "keep":
                    action_lines.append("keep;")
                elif action_type == "markRead":
                    required_capabilities.add("imap4flags")
                    action_lines.append('addflag "\\\\Seen";')
                elif action_type == "markUnread":
                    required_capabilities.add("imap4flags")
                    action_lines.append('removeflag "\\\\Seen";')
                elif action_type == "star":
                    required_capabilities.add("imap4flags")
                    action_lines.append('addflag "\\\\Flagged";')
                elif action_type == "unstar":
                    required_capabilities.add("imap4flags")
                    action_lines.append('removeflag "\\\\Flagged";')
                elif action_type == "stop":
                    action_lines.append("stop;")
                else:
                    raise ValueError(f"不支持的过滤动作: {action_type}")

            if not any(line == "stop;" for line in action_lines):
                action_lines.append("stop;")

            condition_expr = tests[0] if len(tests) == 1 else f"allof({', '.join(tests)})"
            lines.append(f'if {condition_expr} {{')
            lines.extend(f"  {line}" for line in action_lines)
            lines.append("}")

        if required_capabilities:
            capability_list = ", ".join(f'"{item}"' for item in sorted(required_capabilities))
            lines.insert(1, f"require [{capability_list}];")
        return "\n".join(lines)

    @staticmethod
    def _extract_filter_rules(contents: str) -> list[dict[str, Any]]:
        first_line = contents.splitlines()[0] if contents else ""
        if not first_line.startswith(KBMAIL_FILTER_METADATA_PREFIX):
            return []
        payload = first_line.removeprefix(KBMAIL_FILTER_METADATA_PREFIX).strip()
        metadata = json.loads(payload)
        return metadata.get("rules", [])

    async def _get_filter_script(self) -> dict[str, Any] | None:
        data = await self._call(
            ["urn:ietf:params:jmap:core", "urn:ietf:params:jmap:sieve"],
            [
                ["SieveScript/query", {
                    "accountId": self._sieve_account_id,
                    "filter": {"name": KBMAIL_FILTER_SCRIPT_NAME},
                    "limit": 1,
                }, "0"],
                ["SieveScript/get", {
                    "accountId": self._sieve_account_id,
                    "#ids": {"resultOf": "0", "name": "SieveScript/query", "path": "/ids"},
                    "properties": ["id", "name", "blobId", "isActive"],
                }, "1"],
            ],
        )
        for resp in data.get("methodResponses", []):
            if resp[0] == "SieveScript/get":
                items = resp[1].get("list", [])
                return items[0] if items else None
        return None

    async def _get_blob_contents(self, blob_id: str) -> str:
        data = await self._call(
            ["urn:ietf:params:jmap:core", "urn:ietf:params:jmap:blob"],
            [["Blob/get", {
                "accountId": self._sieve_account_id,
                "ids": [blob_id],
            }, "0"]],
        )
        for resp in data.get("methodResponses", []):
            if resp[0] == "Blob/get":
                items = resp[1].get("list", [])
                if items:
                    return items[0].get("data", "")
        return ""

    async def list_filter_rules(self) -> list[dict[str, Any]]:
        script = await self._get_filter_script()
        if not script or not script.get("blobId"):
            return []
        contents = await self._get_blob_contents(script["blobId"])
        return self._extract_filter_rules(contents)

    async def upsert_filter_rules(self, rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
        contents = self._compile_filter_rules(rules)
        upload = await self.upload_blob("kbmail-filters.sieve", "application/sieve", contents.encode("utf-8"))
        script = await self._get_filter_script()
        set_payload: dict[str, Any] = {
            "accountId": self._sieve_account_id,
            "onSuccessActivateScript": "#script",
        }
        if script:
            set_payload["update"] = {
                script["id"]: {
                    "name": KBMAIL_FILTER_SCRIPT_NAME,
                    "blobId": upload["blobId"],
                }
            }
        else:
            set_payload["create"] = {
                "script": {
                    "name": KBMAIL_FILTER_SCRIPT_NAME,
                    "blobId": upload["blobId"],
                }
            }
        await self._call(
            ["urn:ietf:params:jmap:core", "urn:ietf:params:jmap:sieve"],
            [["SieveScript/set", set_payload, "0"]],
        )
        return rules
