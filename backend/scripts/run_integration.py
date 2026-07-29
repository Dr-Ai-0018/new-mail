"""Run integration tests against isolated databases on local Windows services."""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
from urllib.parse import urlsplit, urlunsplit

import asyncpg
from sqlalchemy.engine import make_url

from app.config import settings
from app.services.environment_guard import require_development


TEST_DATABASE = "kbmail_test"
TEST_REDIS_DB = "15"
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def require_local_service(host: str | None, service: str) -> None:
    if host not in LOCAL_HOSTS and os.getenv("ALLOW_REMOTE_INTEGRATION") != "1":
        raise RuntimeError(
            f"Refusing to use non-local {service} host {host!r}; "
            "set ALLOW_REMOTE_INTEGRATION=1 only for a dedicated test service"
        )


def integration_urls() -> tuple[str, str, str]:
    require_development("the integration test runner")
    database = make_url(settings.database_url)
    if not database.drivername.startswith("postgresql"):
        raise RuntimeError("Integration runner requires PostgreSQL")
    require_local_service(database.host, "PostgreSQL")

    admin_url = database.set(drivername="postgresql", database="postgres")
    test_url = database.set(database=TEST_DATABASE)

    redis = urlsplit(settings.redis_url)
    require_local_service(redis.hostname, "Redis")
    test_redis_url = urlunsplit((redis.scheme, redis.netloc, f"/{TEST_REDIS_DB}", redis.query, redis.fragment))

    return (
        admin_url.render_as_string(hide_password=False),
        test_url.render_as_string(hide_password=False),
        test_redis_url,
    )


async def ensure_test_database(admin_url: str) -> None:
    connection = await asyncpg.connect(admin_url)
    try:
        exists = await connection.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", TEST_DATABASE)
        if not exists:
            await connection.execute(f'CREATE DATABASE "{TEST_DATABASE}"')
    finally:
        await connection.close()


def main() -> int:
    admin_url, database_url, redis_url = integration_urls()
    asyncio.run(ensure_test_database(admin_url))

    env = os.environ.copy()
    env.update(
        {
            "DEBUG": "true",
            "DATABASE_URL": database_url,
            "INTEGRATION_DATABASE_URL": database_url,
            "INTEGRATION_REDIS_URL": redis_url,
        }
    )

    print(f"Using isolated PostgreSQL database {TEST_DATABASE} and Redis DB {TEST_REDIS_DB}")
    migration = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        env=env,
        check=False,
    )
    if migration.returncode:
        return migration.returncode
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-m", "integration and not stalwart"],
        env=env,
        check=False,
    ).returncode


if __name__ == "__main__":
    raise SystemExit(main())
