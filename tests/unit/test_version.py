"""The REST server reports the real package version, not a hardcoded string."""

import tomllib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from overte_mcp import __version__
from overte_mcp.http_server import app

PYPROJECT_VERSION = tomllib.loads(
    (Path(__file__).resolve().parents[2] / "pyproject.toml").read_text()
)["project"]["version"]


def test_package_version_matches_pyproject():
    assert __version__ == PYPROJECT_VERSION


@pytest.mark.parametrize(
    "path", ["/api/health", "/health", "/api/v1/diagnostics", "/api/capabilities"]
)
def test_routes_report_package_version(path):
    with TestClient(app) as c:
        assert c.get(path).json()["version"] == PYPROJECT_VERSION


def test_openapi_version():
    assert app.version == PYPROJECT_VERSION


def test_fallback_version_matches_pyproject():
    from overte_mcp import _SOURCE_VERSION

    assert _SOURCE_VERSION == PYPROJECT_VERSION
