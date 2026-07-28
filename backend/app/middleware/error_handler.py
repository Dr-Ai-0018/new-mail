"""全局异常处理"""

import logging

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.responses import JSONResponse

from app.config import settings
from app.exceptions import DevApiError, StalwartError

logger = logging.getLogger(__name__)


def _dev_api_error_doc(code: str) -> str:
    return f"{settings.dev_api_error_docs_url.rstrip('/')}#{code}"


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(DevApiError)
    async def dev_api_error_handler(request: Request, exc: DevApiError):
        return JSONResponse(
            status_code=exc.status_code,
            headers=exc.headers,
            content={
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                    "doc": _dev_api_error_doc(exc.code),
                }
            },
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request: Request, exc: RequestValidationError):
        if request.url.path.startswith("/api/dev/v1"):
            return JSONResponse(
                status_code=422,
                content={
                    "error": {
                        "code": "validation_error",
                        "message": "Request validation failed",
                        "doc": _dev_api_error_doc("validation_error"),
                    }
                },
            )
        return await request_validation_exception_handler(request, exc)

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
        if request.url.path.startswith("/api/dev/v1"):
            return JSONResponse(
                status_code=502,
                content={
                    "error": {
                        "code": "upstream_error",
                        "message": "Mail service temporarily unavailable",
                        "doc": _dev_api_error_doc("upstream_error"),
                    }
                },
            )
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
        if request.url.path.startswith("/api/dev/v1"):
            return JSONResponse(
                status_code=502,
                content={
                    "error": {
                        "code": "upstream_error",
                        "message": "Mail service temporarily unavailable",
                        "doc": _dev_api_error_doc("upstream_error"),
                    }
                },
            )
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
        if request.url.path.startswith("/api/dev/v1"):
            return JSONResponse(
                status_code=500,
                content={
                    "error": {
                        "code": "upstream_error",
                        "message": "Developer API request failed",
                        "doc": _dev_api_error_doc("upstream_error"),
                    }
                },
            )
        return JSONResponse(
            status_code=500,
            content={
                "error": "InternalServerError",
                "message": "服务器内部错误，请稍后重试",
                "detail": None,
            },
        )
