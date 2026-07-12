"""全局异常处理"""

import logging

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from app.exceptions import DevApiError, StalwartError

logger = logging.getLogger(__name__)


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(DevApiError)
    async def dev_api_error_handler(request: Request, exc: DevApiError):
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                    "doc": f"https://docs.example.com/docs/api/errors#{exc.code}",
                }
            },
        )

    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": "HTTPError",
                "message": exc.detail if isinstance(exc.detail, str) else str(exc.detail),
                "detail": None,
            },
        )

    @app.exception_handler(StalwartError)
    async def stalwart_error_handler(request: Request, exc: StalwartError):
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": type(exc).__name__,
                "message": exc.message,
                "detail": exc.detail,
            },
        )

    @app.exception_handler(httpx.HTTPStatusError)
    async def httpx_error_handler(request: Request, exc: httpx.HTTPStatusError):
        return JSONResponse(
            status_code=502,
            content={
                "error": "UpstreamError",
                "message": "邮件服务器暂时不可用",
                "detail": {"upstream_status": exc.response.status_code},
            },
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        logger.exception("Unhandled exception while processing %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={
                "error": "InternalServerError",
                "message": "服务器内部错误，请稍后重试",
                "detail": None,
            },
        )
