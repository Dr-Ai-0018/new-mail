"""Single runtime version source derived from installed package metadata."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
import tomllib


PACKAGE_DISTRIBUTION = "backend"


def resolve_app_version() -> str:
    """Prefer installed metadata; source checkouts read the same pyproject field."""
    try:
        return version(PACKAGE_DISTRIBUTION)
    except PackageNotFoundError:
        pyproject_path = Path(__file__).resolve().parents[1] / "pyproject.toml"
        with pyproject_path.open("rb") as pyproject_file:
            project = tomllib.load(pyproject_file)["project"]
        return str(project["version"])


app_version = resolve_app_version()
