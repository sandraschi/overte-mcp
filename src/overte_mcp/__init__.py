"""Overte MCP Server - domain administration and entity orchestration for the
Overte open-source metaverse platform (Vircadia-lineage fork)."""

from importlib.metadata import PackageNotFoundError, version

# Used only where the package metadata is missing (the PyInstaller sidecar strips
# .dist-info). tests/unit/test_version.py keeps it equal to pyproject's version.
_SOURCE_VERSION = "0.4.1"

try:
    __version__ = version("overte-mcp")
except PackageNotFoundError:
    __version__ = _SOURCE_VERSION
