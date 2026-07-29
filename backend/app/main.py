"""FastAPI 入口"""

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import engine
from app.http import close_http_client, init_http_client
from app.middleware.error_handler import register_exception_handlers
from app.middleware.security_headers import register_security_headers_middleware
from app.redis import close_redis, init_redis
from app.routers import (
    admin,
    auth,
    dev_api,
    developer,
    developer_admin,
    developer_governance,
    emails,
    public_config,
    users,
)
from app.schema_guard import ensure_database_schema
from app.services.delayed_send import delayed_send_worker
from app.version import app_version


@asynccontextmanager
async def lifespan(app: FastAPI):
    stop_delayed_send = asyncio.Event()
    delayed_send_task = None
    try:
        await ensure_database_schema()
        await init_redis()
        await init_http_client()
        delayed_send_task = asyncio.create_task(delayed_send_worker(stop_delayed_send))
        yield
    finally:
        stop_delayed_send.set()
        if delayed_send_task is not None:
            await delayed_send_task
        await close_http_client()
        await close_redis()
        await engine.dispose()


app = FastAPI(
    title=settings.app_name,
    version=app_version,
    lifespan=lifespan,
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 路由
register_security_headers_middleware(app)
register_exception_handlers(app)
app.include_router(auth.router, prefix="/api/v1")
app.include_router(public_config.router, prefix="/api/v1")
app.include_router(admin.router, prefix="/api/v1")
app.include_router(emails.router, prefix="/api/v1")
app.include_router(users.router, prefix="/api/v1")
app.include_router(developer.router, prefix="/api/v1")
app.include_router(developer_admin.router, prefix="/api/v1")
app.include_router(developer_governance.router, prefix="/api/v1")
app.include_router(dev_api.router)


@app.get("/api/v1/health")
async def health():
    return {"status": "ok", "app": settings.app_name}
