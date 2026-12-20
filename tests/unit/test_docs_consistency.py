"""Docs must match the code: tool counts, tool names, versions."""

import asyncio
import json
import re
import tomllib
from pathlib import Path

from overte_mcp import __version__
from overte_mcp.server import mcp

ROOT = Path(__file__).resolve().parents[2]


def _tool_names() -> set[str]:
    return {t.name for t in asyncio.run(mcp.list_tools())}


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_readme_tool_count_matches_registered_tools():
    m = re.search(r"\*\*(\d+) MCP tools\*\*", _read("README.md"))
    assert m, "README must state '**N MCP tools**'"
    assert int(m.group(1)) == len(_tool_names())


def test_every_tool_in_tools_md():
    text = _read("docs/TOOLS.md")
    missing = sorted(n for n in _tool_names() if n not in text)
    assert not missing, f"missing from docs/TOOLS.md: {missing}"


def test_every_tool_in_readme():
    text = _read("README.md")
    missing = sorted(n for n in _tool_names() if n not in text)
    assert not missing, f"missing from README.md: {missing}"


def test_help_mentions_new_tools():
    text = _read("webapp/src/pages/help.tsx")
    for name in ("overte_props_list", "overte_prop_spawn", "overte_zone_spawn"):
        assert name in text


def test_every_tool_in_help_or_tools_md():
    help_text = _read("webapp/src/pages/help.tsx")
    tools_md = _read("docs/TOOLS.md")
    missing = sorted(n for n in _tool_names() if n not in help_text and n not in tools_md)
    assert not missing


def test_versions_agree():
    py = tomllib.loads(_read("pyproject.toml"))["project"]["version"]
    manifest = json.loads(_read("mcpb/manifest.json"))["version"]
    server = json.loads(_read("server.json"))["version"]
    glama = json.loads(_read("glama.json"))["version"]
    assert py == manifest == server == glama == __version__ == "0.4.0"
