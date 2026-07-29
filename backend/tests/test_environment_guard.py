from __future__ import annotations

from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.config import Settings
from app.services.environment_guard import EnvironmentGuardError, require_development
from scripts import dev_api_demo, run_dev, run_integration, run_stalwart_integration


SECURE_PRODUCTION = {
    "kbmail_env": "production",
    "debug": False,
    "auto_migrate_on_startup": False,
    "allow_legacy_db_bootstrap": False,
    "secret_key": "test-production-secret",
    "jwt_secret": "test-production-jwt-secret-at-least-32-bytes",
    "aes_key": "12345678901234567890123456789012",
}


def test_development_allows_development_defaults() -> None:
    config = Settings(_env_file=None, kbmail_env="development", debug=True)

    assert config.is_production is False


def test_production_accepts_safe_explicit_contract() -> None:
    config = Settings(_env_file=None, **SECURE_PRODUCTION)

    assert config.is_production is True


@pytest.mark.parametrize(
    ("override", "expected"),
    [
        ({"debug": True}, "DEBUG must be false"),
        ({"auto_migrate_on_startup": True}, "AUTO_MIGRATE_ON_STARTUP must be false"),
        ({"allow_legacy_db_bootstrap": True}, "ALLOW_LEGACY_DB_BOOTSTRAP must be false"),
        ({"secret_key": "change-me-in-production"}, "SECRET_KEY must not use a placeholder"),
        ({"jwt_secret": "change-me-jwt-secret-at-least-32-bytes"}, "JWT_SECRET must not use a placeholder"),
        ({"aes_key": "change-me-32-byte-aes-key-here!!"}, "AES_KEY must not use a placeholder"),
    ],
)
def test_production_rejects_development_only_or_placeholder_values(
    override: dict[str, object],
    expected: str,
) -> None:
    with pytest.raises(ValidationError, match=expected):
        Settings(_env_file=None, **(SECURE_PRODUCTION | override))


def test_guard_rejects_production() -> None:
    config = Settings(_env_file=None, **SECURE_PRODUCTION)

    with pytest.raises(EnvironmentGuardError, match="KBMAIL_ENV=production"):
        require_development("test operation", config=config)


def test_run_dev_rejects_production_before_starting_uvicorn(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(run_dev, "Settings", lambda: SimpleNamespace(is_production=True))
    monkeypatch.setattr(run_dev, "load_dotenv", lambda *_: None)

    with pytest.raises(EnvironmentGuardError, match="native development server"):
        run_dev.main()


def test_integration_rejects_production_even_with_remote_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(run_integration.settings, "kbmail_env", "production")
    monkeypatch.setenv("ALLOW_REMOTE_INTEGRATION", "1")

    with pytest.raises(EnvironmentGuardError, match="integration test runner"):
        run_integration.integration_urls()


def test_stalwart_runner_requires_explicit_opt_in(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("RUN_STALWART_INTEGRATION", raising=False)

    with pytest.raises(RuntimeError, match="RUN_STALWART_INTEGRATION=1"):
        run_stalwart_integration.main()


def test_dev_api_demo_rejects_production_before_reading_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.services.environment_guard.settings.kbmail_env", "production")
    monkeypatch.delenv("KBM_TOKEN", raising=False)

    with pytest.raises(EnvironmentGuardError, match="Dev API demo"):
        dev_api_demo.main()
