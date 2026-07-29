"""Environment identity guards for commands that must never touch production data."""

from __future__ import annotations

from app.config import Settings, settings


class EnvironmentGuardError(RuntimeError):
    """Raised before a development-only command can mutate a production target."""


def require_development(operation: str, *, config: Settings | None = None) -> None:
    """Reject commands that create test data or otherwise mutate development services."""
    active_config = config or settings
    if active_config.is_production:
        raise EnvironmentGuardError(
            f"Refusing to run {operation} while KBMAIL_ENV=production. "
            "Use a development environment with isolated test services instead."
        )
