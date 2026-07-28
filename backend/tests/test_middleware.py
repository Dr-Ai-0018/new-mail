from __future__ import annotations

import pytest
from fastapi import Depends, FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient

from app.config import settings
from app.exceptions import DevApiError
from app.main import app
from app.middleware.error_handler import register_exception_handlers
from app.middleware.rate_limit import rate_limit
from app.middleware.security_headers import register_security_headers_middleware


@pytest.mark.asyncio
async def test_rate_limit_allows_and_then_blocks(monkeypatch, fake_redis):
    test_app = FastAPI()

    @test_app.get("/limited")
    async def limited(_: None = rate_limit("test-limit", 1, 60)):
        return {"ok": True}

    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        first = await client.get("/limited")
        second = await client.get("/limited")

    assert first.status_code == 200
    assert second.status_code == 429


@pytest.mark.asyncio
async def test_rate_limit_fail_closed_when_redis_missing(monkeypatch):
    from app.middleware import rate_limit as rate_limit_module

    monkeypatch.setattr(rate_limit_module, "get_redis", lambda: None)
    test_app = FastAPI()

    @test_app.get("/limited")
    async def limited(_: None = rate_limit("test-limit-closed", 1, 60, fail_closed=True)):
        return {"ok": True}

    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/limited")

    assert response.status_code == 503


@pytest.mark.asyncio
async def test_error_handler_returns_json_for_http_and_unhandled_exceptions():
    test_app = FastAPI()
    register_exception_handlers(test_app)

    @test_app.get("/http-error")
    async def http_error():
        raise HTTPException(status_code=418, detail="teapot")

    @test_app.get("/boom")
    async def boom():
        raise RuntimeError("boom")

    transport = ASGITransport(app=test_app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        http_error_response = await client.get("/http-error")
        boom_response = await client.get("/boom")

    assert http_error_response.status_code == 418
    assert http_error_response.json()["error"] == "HTTPError"
    assert boom_response.status_code == 500
    assert boom_response.json()["error"] == "InternalServerError"


@pytest.mark.asyncio
async def test_developer_error_docs_use_runtime_configuration(monkeypatch):
    monkeypatch.setattr(settings, "dev_api_error_docs_url", "https://docs.example.test/errors/")
    test_app = FastAPI()
    register_exception_handlers(test_app)

    @test_app.get("/api/dev/v1/boom")
    async def dev_error():
        raise DevApiError("sample_error", "sample")

    transport = ASGITransport(app=test_app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/api/dev/v1/boom")

    assert response.status_code == 401
    assert response.json()["error"]["doc"] == "https://docs.example.test/errors#sample_error"


@pytest.mark.asyncio
async def test_security_headers_present_on_health_response(client):
    response = await client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert "content-security-policy" in response.headers
