"""MCP tool implementations for the prop catalogue: list ready-made props and spawn them.
Thin calls to this server's own REST API (see props_routes.py); failures come back as
status "error" with the backend's reason, never a made-up success.
"""

from typing import Any

from .world import _call


async def list_props_impl(category: str | None = None) -> dict[str, Any]:
    """Catalogue as a compact list (id, name, category, description, part count, recolorable)."""
    result = await _call("GET", "/props")
    if result.get("status") != "success":
        return result
    props = [
        {
            "id": p.get("id"),
            "name": p.get("name"),
            "category": p.get("category"),
            "description": p.get("description"),
            "parts": len(p.get("parts") or []),
            "recolorable": bool(p.get("recolorable", True)),
        }
        for p in result.get("props", [])
        if category is None or p.get("category") == category
    ]
    return {
        "status": "success",
        "props": props,
        "errors": result.get("errors", []),
        "categories": result.get("categories", []),
    }


async def spawn_prop_impl(body: dict[str, Any]) -> dict[str, Any]:
    return await _call("POST", "/props/spawn", body)
