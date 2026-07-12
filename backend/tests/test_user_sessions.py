from __future__ import annotations

import pytest
from sqlalchemy import select

from app.models.audit_log import AuditLog
from app.models.user_session import UserSession
from app.security.jwt import decode_token


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _login(client, username: str, user_agent: str):
    response = await client.post(
        "/api/v1/auth/login",
        headers={"User-Agent": user_agent},
        json={"username": username, "password": "StrongPass1"},
    )
    assert response.status_code == 200
    return response.json()


@pytest.mark.asyncio
async def test_session_list_rotation_remote_revoke_and_current_protection(
    client, user, session_factory
):
    chrome = await _login(
        client,
        user.username,
        "Mozilla/5.0 (Windows NT 10.0) Chrome/126.0.0.0 Safari/537.36",
    )
    firefox = await _login(
        client,
        user.username,
        "Mozilla/5.0 (X11; Linux x86_64) Firefox/128.0",
    )
    chrome_sid = decode_token(chrome["access_token"])["sid"]
    firefox_sid = decode_token(firefox["access_token"])["sid"]

    listed = await client.get("/api/v1/users/sessions", headers=_bearer(chrome["access_token"]))
    assert listed.status_code == 200
    sessions = {item["id"]: item for item in listed.json()["sessions"]}
    assert set(sessions) == {chrome_sid, firefox_sid}
    assert sessions[chrome_sid]["isCurrent"] is True
    assert sessions[chrome_sid]["deviceLabel"] == "Chrome on Windows"
    assert sessions[firefox_sid]["deviceLabel"] == "Firefox on Linux"

    cannot_delete_current = await client.delete(
        f"/api/v1/users/sessions/{chrome_sid}",
        headers=_bearer(chrome["access_token"]),
    )
    assert cannot_delete_current.status_code == 400

    revoked = await client.delete(
        f"/api/v1/users/sessions/{firefox_sid}",
        headers=_bearer(chrome["access_token"]),
    )
    assert revoked.status_code == 200
    assert revoked.json() == {"status": "ok"}

    old_access = await client.get("/api/v1/auth/me", headers=_bearer(firefox["access_token"]))
    assert old_access.status_code == 401
    old_refresh = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": firefox["refresh_token"]},
    )
    assert old_refresh.status_code == 401

    rotated = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": chrome["refresh_token"]},
    )
    assert rotated.status_code == 200
    assert decode_token(rotated.json()["access_token"])["sid"] == chrome_sid
    reused_old_refresh = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": chrome["refresh_token"]},
    )
    assert reused_old_refresh.status_code == 401

    listed_after = await client.get(
        "/api/v1/users/sessions",
        headers=_bearer(rotated.json()["access_token"]),
    )
    assert [item["id"] for item in listed_after.json()["sessions"]] == [chrome_sid]

    async with session_factory() as session:
        firefox_row = await session.get(UserSession, firefox_sid)
        assert firefox_row.revoked_at is not None
        audit = (
            await session.execute(
                select(AuditLog).where(
                    AuditLog.action == "user.session_revoke",
                    AuditLog.user_id == user.id,
                )
            )
        ).scalar_one()
        assert audit.detail["session_id"] == firefox_sid


@pytest.mark.asyncio
async def test_logout_revokes_only_current_session_and_cross_user_delete_is_hidden(
    client, user, admin_user
):
    first = await _login(client, user.username, "Mozilla/5.0 Windows Chrome/126")
    second = await _login(client, user.username, "Mozilla/5.0 Linux Firefox/128")
    admin = await _login(client, admin_user.username, "Mozilla/5.0 macOS Safari/17")
    admin_sid = decode_token(admin["access_token"])["sid"]

    hidden = await client.delete(
        f"/api/v1/users/sessions/{admin_sid}",
        headers=_bearer(first["access_token"]),
    )
    assert hidden.status_code == 404

    logout = await client.post("/api/v1/auth/logout", headers=_bearer(first["access_token"]))
    assert logout.status_code == 200

    first_me = await client.get("/api/v1/auth/me", headers=_bearer(first["access_token"]))
    assert first_me.status_code == 401
    second_me = await client.get("/api/v1/auth/me", headers=_bearer(second["access_token"]))
    assert second_me.status_code == 200
