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


def test_prop_ids_in_docstrings_exist_in_catalogue():
    from overte_mcp.props import load_catalogue

    ids = {p.id for p in load_catalogue()[0]}
    tools = {t.name: t for t in asyncio.run(mcp.list_tools())}
    for tool in ("overte_prop_spawn", "overte_props_list"):
        doc = tools[tool].description or ""
        quoted = re.findall(r'prop="([^"]+)"', doc)
        if tool == "overte_prop_spawn":
            assert quoted, "overte_prop_spawn docstring should show prop examples"
        assert set(quoted) <= ids, f"{tool} quotes unknown prop ids {set(quoted) - ids}"


def test_rest_tool_names_match_mcp_registry():
    from fastapi.testclient import TestClient

    from overte_mcp.http_server import app

    client = TestClient(app)
    names = _tool_names()
    assert {t["name"] for t in client.get("/api/tools").json()["tools"]} == names
    assert set(client.get("/api/capabilities").json()["tools"]) == names
