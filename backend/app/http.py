"""共享 HTTP 客户端管理"""

import httpx

shared_http_client: httpx.AsyncClient | None = None


async def init_http_client() -> None:
    global shared_http_client
    if shared_http_client is None:
        shared_http_client = httpx.AsyncClient(timeout=30.0, http2=True)


async def close_http_client() -> None:
    global shared_http_client
    if shared_http_client is not None:
        await shared_http_client.aclose()
        shared_http_client = None


def get_http_client() -> httpx.AsyncClient:
    if shared_http_client is None:
        raise RuntimeError("HTTP client is not initialized")
    return shared_http_client
