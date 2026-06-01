"""Stalwart 管理 API 客户端 — 账户的创建/删除/修改"""

import secrets

import httpx

from app.config import settings
from app.exceptions import StalwartError


class StalwartAdminClient:
    def __init__(self):
        self.base_url = settings.stalwart_url.rstrip("/")
        self.auth = (settings.stalwart_admin_user, settings.stalwart_admin_pass)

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

    async def create_account(self, username: str, display_name: str) -> str:
        """创建 Stalwart 邮箱账户，返回生成的 app-password"""
        app_password = secrets.token_urlsafe(32)
        email = f"{username}@example.com"

        async with self._client() as client:
            try:
                r = await client.post("/api/principal", json={
                    "type": "individual",
                    "name": username,
                    "description": display_name,
                    "emails": [email],
                    "secrets": [app_password],
                    "roles": ["user"],
                })
                r.raise_for_status()
            except Exception as exc:
                self._raise_stalwart_error(exc, "创建邮箱账户失败")

        return app_password

    async def delete_account(self, username: str) -> None:
        """删除 Stalwart 邮箱账户"""
        async with self._client() as client:
            try:
                r = await client.delete(f"/api/principal/{username}")
                r.raise_for_status()
            except Exception as exc:
                self._raise_stalwart_error(exc, "删除邮箱账户失败")

    async def get_account(self, username: str) -> dict | None:
        """查询账户信息"""
        async with self._client() as client:
            try:
                r = await client.get(f"/api/principal/{username}")
                if r.status_code == 404:
                    return None
                r.raise_for_status()
                return r.json().get("data")
            except Exception as exc:
                self._raise_stalwart_error(exc, "查询邮箱账户失败")

    async def reset_app_password(self, username: str) -> str:
        """重置 app-password，返回新密码"""
        new_password = secrets.token_urlsafe(32)
        async with self._client() as client:
            try:
                r = await client.patch(f"/api/principal/{username}", json=[
                    {"action": "addItem", "field": "secrets", "value": new_password},
                ])
                r.raise_for_status()
            except Exception as exc:
                self._raise_stalwart_error(exc, "重置 app-password 失败")
        return new_password

    async def update_display_name(self, username: str, display_name: str) -> None:
        """更新账户显示名称"""
        async with self._client() as client:
            try:
                r = await client.patch(f"/api/principal/{username}", json=[
                    {"action": "set", "field": "description", "value": display_name},
                ])
                r.raise_for_status()
            except Exception as exc:
                self._raise_stalwart_error(exc, "更新邮箱账户资料失败")

    async def list_accounts(self) -> list[dict]:
        """列出所有账户"""
        async with self._client() as client:
            try:
                r = await client.get("/api/principal")
                r.raise_for_status()
                return r.json().get("data", {}).get("items", [])
            except Exception as exc:
                self._raise_stalwart_error(exc, "获取账户列表失败")


stalwart_admin = StalwartAdminClient()
