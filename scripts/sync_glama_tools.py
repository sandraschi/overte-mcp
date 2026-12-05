"""Regenerate glama.json "tools" from the server's own tools/list (in-memory MCP client).

Run: uv run python scripts/sync_glama_tools.py [--check]
--check exits 1 if glama.json is out of date instead of writing it.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

from fastmcp import Client

from overte_mcp.server import mcp

GLAMA = Path(__file__).resolve().parents[1] / "glama.json"


async def live_tools() -> list[dict]:
    async with Client(mcp) as c:
        tools = await c.list_tools()
    out = []
    for t in tools:
        schema = dict(t.inputSchema or {})
        props = {k: v for k, v in (schema.get("properties") or {}).items() if k != "ctx"}
        schema["properties"] = props
        if "required" in schema:
            schema["required"] = [r for r in schema["required"] if r != "ctx"]
        first = (t.description or "").strip().split("\n\n")[0]
        out.append({"name": t.name, "description": " ".join(first.split()), "inputSchema": schema})
    return sorted(out, key=lambda x: x["name"])


def main() -> int:
    data = json.loads(GLAMA.read_text(encoding="utf-8"))
    tools = asyncio.run(live_tools())
    if "--check" in sys.argv:
        same = [t["name"] for t in data.get("tools", [])] == [t["name"] for t in tools]
        print(f"glama.json tools {'in sync' if same else 'OUT OF DATE'} ({len(tools)} live)")
        return 0 if same else 1
    data["tools"] = tools
    GLAMA.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"glama.json: {len(tools)} tools")
    return 0


if __name__ == "__main__":
    sys.exit(main())
