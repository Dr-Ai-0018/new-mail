from __future__ import annotations

import pytest

from scripts import run_dev


def test_dev_server_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("KBMAIL_BACKEND_HOST", raising=False)
    monkeypatch.delenv("KBMAIL_BACKEND_PORT", raising=False)

    assert run_dev.dev_host() == "127.0.0.1"
    assert run_dev.dev_port() == 8200


def test_dev_server_accepts_environment_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KBMAIL_BACKEND_HOST", "localhost")
    monkeypatch.setenv("KBMAIL_BACKEND_PORT", "8299")

    assert run_dev.dev_host() == "localhost"
    assert run_dev.dev_port() == 8299


@pytest.mark.parametrize("value", ["not-a-port", "0", "65536"])
def test_dev_server_rejects_invalid_ports(
    monkeypatch: pytest.MonkeyPatch,
    value: str,
) -> None:
    monkeypatch.setenv("KBMAIL_BACKEND_PORT", value)

    with pytest.raises(RuntimeError, match="KBMAIL_BACKEND_PORT"):
        run_dev.dev_port()
