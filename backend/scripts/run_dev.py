"""Start the native development server with local environment overrides."""

from __future__ import annotations

import os
from pathlib import Path

import uvicorn
from dotenv import load_dotenv

from app.config import Settings
from app.services.environment_guard import require_development


DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8200


def dev_host() -> str:
    return os.getenv("KBMAIL_BACKEND_HOST", DEFAULT_HOST).strip() or DEFAULT_HOST


def dev_port() -> int:
    raw_value = os.getenv("KBMAIL_BACKEND_PORT", str(DEFAULT_PORT)).strip()
    try:
        port = int(raw_value)
    except ValueError as exc:
        raise RuntimeError(f"KBMAIL_BACKEND_PORT must be an integer, got {raw_value!r}") from exc
    if not 1 <= port <= 65535:
        raise RuntimeError("KBMAIL_BACKEND_PORT must be between 1 and 65535")
    return port


def main() -> None:
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    require_development("the native development server", config=Settings())
    uvicorn.run(
        "app.main:app",
        host=dev_host(),
        port=dev_port(),
        reload=True,
    )


if __name__ == "__main__":
    main()
