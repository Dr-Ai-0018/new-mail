from __future__ import annotations

import logging

from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
import pytest
from redis.exceptions import RedisError
from sqlalchemy import select
from starlette.requests import Request

from app import deps
from app.models.user import User
from app.security.jwt import create_access_token, create_refresh_token
from app.security.token_store import refresh_token_exists, require_redis_client, revoke_refresh_tokens, store_refresh_token
from app.services.jmap_client import JMAPClient


def make_request(path: str = "/test") -> Request:
    return Request({
        "type": "http",
        "method": "GET",
        "path": path,
        "headers": [],
        "scheme": "http",
        "server": ("testserver", 80),
        "client": ("127.0.0.1", 12345),
    })


def make_credentials(token: str) -> HTTPAuthorizationCredentials:
    return HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)


def test_cached_password_reuses_plaintext(monkeypatch: pytest.MonkeyPatch):
    decrypt_calls: list[bytes] = []
    deps._pwd_cache.clear()

    def fake_decrypt(encrypted_password: bytes) -> str:
        decrypt_calls.append(encrypted_password)
        return f"pwd-{len(decrypt_calls)}"

    monkeypatch.setattr(deps, "decrypt", fake_decrypt)

    assert deps._get_cached_password(1, b"cipher-a") == "pwd-1"
    assert deps._get_cached_password(1, b"cipher-a") == "pwd-1"
    assert deps._get_cached_password(1, b"cipher-b") == "pwd-2"
    assert decrypt_calls == [b"cipher-a", b"cipher-b"]
    deps._pwd_cache.clear()


def test_cached_password_can_be_explicitly_invalidated(monkeypatch: pytest.MonkeyPatch):
    decrypt_calls: list[bytes] = []
    deps._pwd_cache.clear()

    def fake_decrypt(encrypted_password: bytes) -> str:
        decrypt_calls.append(encrypted_password)
        return f"pwd-{len(decrypt_calls)}"

    monkeypatch.setattr(deps, "decrypt", fake_decrypt)

    assert deps._get_cached_password(7, b"cipher-a") == "pwd-1"
    deps.invalidate_cached_password(7)
    assert deps._get_cached_password(7, b"cipher-a") == "pwd-2"
    assert decrypt_calls == [b"cipher-a", b"cipher-a"]
    deps._pwd_cache.clear()


@pytest.mark.asyncio
async def test_get_current_user_and_admin_paths(session_factory, user):
    access_token = create_access_token(user.id, user.username, user.token_version)
    request = make_request("/api/v1/auth/me")

    async with session_factory() as session:
        current_user = await deps.get_current_user(request, make_credentials(access_token), session)
        assert current_user.id == user.id

        db_user = (await session.execute(select(User).where(User.id == user.id))).scalar_one()
        db_user.token_version += 1
        await session.commit()

        with pytest.raises(HTTPException) as revoked:
            await deps.get_current_user(request, make_credentials(access_token), session)
        assert revoked.value.status_code == 401
        assert revoked.value.detail == "Token revoked"

        new_access_token = create_access_token(user.id, user.username, db_user.token_version)
        db_user.is_active = False
        await session.commit()

        with pytest.raises(HTTPException) as inactive:
            await deps.get_current_user(request, make_credentials(new_access_token), session)
        assert inactive.value.status_code == 401
        assert inactive.value.detail == "User not found or inactive"

    with pytest.raises(HTTPException) as invalid:
        async with session_factory() as session:
            await deps.get_current_user(request, make_credentials(create_refresh_token(user.id)), session)
    assert invalid.value.status_code == 401
    assert invalid.value.detail == "Invalid token"

    regular_user = User(is_admin=False)
    with pytest.raises(HTTPException) as forbidden:
        await deps.require_admin(regular_user)
    assert forbidden.value.status_code == 403

    admin_user = User(is_admin=True)
    assert await deps.require_admin(admin_user) is admin_user


@pytest.mark.asyncio
async def test_get_jmap_client_success_and_decrypt_failure(monkeypatch: pytest.MonkeyPatch, user, caplog):
    deps._pwd_cache.clear()
    monkeypatch.setattr(deps, "decrypt", lambda encrypted_password: "app-password")
    monkeypatch.setattr(deps, "get_http_client", lambda: object())
    client = await deps.get_jmap_client(user)
    assert isinstance(client, JMAPClient)
    assert client.username == user.stalwart_username

    deps._pwd_cache.clear()
    monkeypatch.setattr(deps, "decrypt", lambda encrypted_password: (_ for _ in ()).throw(ValueError("boom")))
    with caplog.at_level(logging.ERROR, logger="app.deps"):
        with pytest.raises(HTTPException) as exc:
            await deps.get_jmap_client(user)
    assert exc.value.status_code == 500
    assert any(
        "jmap_client " in record.getMessage()
        and f"user_id={user.id}" in record.getMessage()
        and "outcome=credential_decrypt_failed" in record.getMessage()
        for record in caplog.records
    )


@pytest.mark.asyncio
async def test_get_jmap_client_reloads_after_password_ciphertext_changes(monkeypatch: pytest.MonkeyPatch, user):
    deps._pwd_cache.clear()
    decrypt_calls: list[bytes] = []

    def fake_decrypt(encrypted_password: bytes) -> str:
        decrypt_calls.append(encrypted_password)
        return f"app-password-{len(decrypt_calls)}"

    monkeypatch.setattr(deps, "decrypt", fake_decrypt)
    monkeypatch.setattr(deps, "get_http_client", lambda: object())

    first = await deps.get_jmap_client(user)
    assert first.auth[1] == "app-password-1"
    first_ciphertext = decrypt_calls[0]

    user.encrypted_app_password = b"updated-ciphertext"
    second = await deps.get_jmap_client(user)
    assert second.auth[1] == "app-password-2"
    assert decrypt_calls == [first_ciphertext, b"updated-ciphertext"]
    deps._pwd_cache.clear()


@pytest.mark.asyncio
async def test_token_store_roundtrip_and_fail_closed(fake_redis, monkeypatch: pytest.MonkeyPatch, caplog):
    refresh_token = create_refresh_token(99)
    await store_refresh_token(99, refresh_token)
    assert await refresh_token_exists(99, refresh_token) is True
    assert await revoke_refresh_tokens(99) is True
    assert await refresh_token_exists(99, refresh_token) is False

    access_token = create_access_token(99, "tester")
    await store_refresh_token(99, access_token)
    assert await refresh_token_exists(99, access_token) is False

    monkeypatch.setattr("app.security.token_store.get_redis", lambda: None)
    with pytest.raises(HTTPException) as unavailable:
        require_redis_client()
    assert unavailable.value.status_code == 503
    with caplog.at_level(logging.WARNING, logger="app.security.token_store"):
        assert await refresh_token_exists(99, refresh_token) is False
        assert await revoke_refresh_tokens(99, fail_closed=False) is False
    messages = [record.getMessage() for record in caplog.records]
    assert any(
        "token_store " in message
        and "action=refresh_token_exists" in message
        and "user_id=99" in message
        and "outcome=redis_unavailable" in message
        for message in messages
    )
    assert any(
        "token_store " in message
        and "action=revoke_refresh_tokens" in message
        and "user_id=99" in message
        and "outcome=redis_unavailable" in message
        for message in messages
    )

    class ErrorRedis:
        async def set(self, *args, **kwargs):
            raise RedisError("boom")

        async def exists(self, *args, **kwargs):
            raise RedisError("boom")

        async def scan_iter(self, match=None):
            yield "refresh:99:token"

        async def delete(self, *keys):
            raise RedisError("boom")

    monkeypatch.setattr("app.security.token_store.get_redis", lambda: ErrorRedis())
    with pytest.raises(HTTPException) as store_error:
        await store_refresh_token(99, refresh_token)
    assert store_error.value.status_code == 503
    assert await refresh_token_exists(99, refresh_token) is False
    with pytest.raises(HTTPException) as revoke_error:
        await revoke_refresh_tokens(99, fail_closed=True)
    assert revoke_error.value.status_code == 503
