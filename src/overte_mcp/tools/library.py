"""MCP tool implementations for saved projects and locations and the live places directory.
Thin calls to this server's own REST API (see library_routes.py).
"""

from typing import Any
from urllib.parse import quote

from .world import _call


async def list_library_impl(section: str) -> dict[str, Any]:
    return await _call("GET", f"/library/{quote(section, safe='')}")


async def get_library_impl(section: str, item_id: str) -> dict[str, Any]:
    return await _call("GET", f"/library/{quote(section, safe='')}/{quote(item_id, safe='')}")


async def delete_library_impl(section: str, item_id: str, confirm: bool) -> dict[str, Any]:
    path = f"/library/{quote(section, safe='')}/{quote(item_id, safe='')}"
    return await _call("DELETE", f"{path}?confirm={str(confirm).lower()}")


async def save_location_impl(
    item_id: str, fields: dict[str, Any], revision: int | None
) -> dict[str, Any]:
    body = {"fields": fields, "revision": revision}
    return await _call("PUT", f"/library/locations/{quote(item_id, safe='')}", body)


async def browse_places_impl(rating: str) -> dict[str, Any]:
    return await _call("GET", f"/places?rating={quote(rating, safe='')}")
