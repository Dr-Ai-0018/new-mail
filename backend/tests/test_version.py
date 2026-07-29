from app.main import app
from app.version import app_version, resolve_app_version


def test_fastapi_runtime_version_uses_package_metadata() -> None:
    assert app.version == app_version
    assert resolve_app_version() == app_version
    assert app_version == "0.3.0"
