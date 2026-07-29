"""Run destructive-but-cleaned Stalwart tests with an isolated local database."""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys

from app.config import settings
from app.services.environment_guard import require_development
from scripts.run_integration import ensure_test_database, integration_urls


def main() -> int:
    require_development("the live Stalwart integration runner")
    if os.getenv("RUN_STALWART_INTEGRATION") != "1":
        raise RuntimeError(
            "Refusing to touch Stalwart without RUN_STALWART_INTEGRATION=1. "
            "This runner creates and cleans up random temporary accounts."
        )
    if not settings.stalwart_admin_user or not settings.stalwart_admin_pass:
        raise RuntimeError("Stalwart administrator credentials are not configured")

    admin_url, database_url, redis_url = integration_urls()
    asyncio.run(ensure_test_database(admin_url))

    env = os.environ.copy()
    env.update(
        {
            "DEBUG": "true",
            "DATABASE_URL": database_url,
            "INTEGRATION_DATABASE_URL": database_url,
            "INTEGRATION_REDIS_URL": redis_url,
            "RUN_STALWART_INTEGRATION": "1",
        }
    )

    print(
        "Using isolated PostgreSQL database kbmail_test and configured "
        f"Stalwart domain {settings.mail_domain}"
    )
    migration = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        env=env,
        check=False,
    )
    if migration.returncode:
        return migration.returncode
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "tests/integration/test_stalwart_live.py",
        ],
        env=env,
        check=False,
    ).returncode


if __name__ == "__main__":
    raise SystemExit(main())
