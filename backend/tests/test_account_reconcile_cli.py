from __future__ import annotations

import json
import logging

import pytest

from app.services.account_reconcile import ReconcileResult
from scripts import account_reconcile


class StubService:
    def __init__(self, result: ReconcileResult):
        self.result = result
        self.inspected: tuple[str, str | None] | None = None
        self.bound: tuple[str, str, str, str | None] | None = None

    async def preflight(self) -> ReconcileResult:
        return self.result

    async def inspect(self, username: str, stalwart_username: str | None) -> ReconcileResult:
        self.inspected = (username, stalwart_username)
        return self.result

    async def bind_admin(
        self,
        username: str,
        local_password: str,
        jmap_password: str,
        stalwart_username: str | None,
    ) -> ReconcileResult:
        self.bound = (username, local_password, jmap_password, stalwart_username)
        return self.result


def _result() -> ReconcileResult:
    return ReconcileResult(
        environment="production",
        targets={
            "database": {"host": "db.example.test", "database": "kbmail"},
            "redis": {"host": "redis.example.test", "db": "0"},
            "stalwart": {"origin": "https://mail.example.test", "domain": "example.test", "management_mode": "modern"},
        },
        service_status={"config": "available", "database": "available", "redis": "available", "stalwart_management": "available", "stalwart_domain": "verified"},
    )


def test_preflight_json_uses_stable_schema_and_redacts_secrets(capsys):
    service = StubService(_result())

    assert account_reconcile.main(["preflight", "--json"], service=service) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["schema_version"] == 2
    assert list(payload) == [
        "admin_state",
        "credential_source",
        "environment",
        "errors",
        "jmap_status",
        "mapping_state",
        "schema_version",
        "service_status",
        "targets",
    ]
    assert "password" not in json.dumps(payload).casefold()


def test_json_mode_temporarily_suppresses_logs_and_restores_logging(monkeypatch, capsys):
    service = StubService(_result())
    logger = logging.getLogger("account-reconcile-test")
    original_disable = logging.root.manager.disable
    calls: list[bool] = []

    async def preflight_with_log() -> ReconcileResult:
        logger.warning("must not prefix JSON")
        calls.append(logging.root.manager.disable >= logging.CRITICAL)
        return service.result

    monkeypatch.setattr(service, "preflight", preflight_with_log)
    assert account_reconcile.main(["preflight", "--json"], service=service) == 0

    assert calls == [True]
    assert logging.root.manager.disable == original_disable
    assert "must not prefix JSON" not in capsys.readouterr().out


def test_inspect_forwards_only_account_names_and_returns_mapping_exit_code(capsys):
    result = _result()
    result.mapping_state = "conflict"
    service = StubService(result)

    assert account_reconcile.main(
        ["inspect", "--username", "local", "--stalwart-username", "remote"], service=service
    ) == 5

    assert service.inspected == ("local", "remote")
    output = capsys.readouterr().out
    assert "mapping_state: conflict" in output
    assert "database_target: db.example.test/kbmail" in output


def test_cli_rejects_password_arguments():
    with pytest.raises(SystemExit) as exc:
        account_reconcile.main(["inspect", "--username", "operator", "--password", "secret"])

    assert exc.value.code == 2


def test_bind_admin_confirmation_mismatch_reports_the_reason(capsys):
    """The mismatch path is the one a human actually hits, so it must not crash."""
    def mismatched():
        raise ValueError("local_password_confirmation_mismatch")

    with pytest.raises(SystemExit) as exc:
        account_reconcile.main(
            ["bind-admin", "--username", "operator"],
            service=StubService(_result()),
            credential_reader=mismatched,
        )

    assert exc.value.code == 2
    assert "local_password_confirmation_mismatch" in capsys.readouterr().err


def test_bind_admin_reads_secrets_interactively_without_printing_them(capsys):
    result = _result()
    result.mapping_state = "linked"
    result.jmap_status = "verified"
    result.admin_state = "ready"
    result.credential_source = "external_bind"
    service = StubService(result)

    assert account_reconcile.main(
        ["bind-admin", "--username", "operator", "--stalwart-username", "principal", "--json"],
        service=service,
        credential_reader=lambda: ("local-secret", "jmap-secret"),
    ) == 0

    assert service.bound == ("operator", "local-secret", "jmap-secret", "principal")
    output = capsys.readouterr().out
    assert "local-secret" not in output
    assert "jmap-secret" not in output
