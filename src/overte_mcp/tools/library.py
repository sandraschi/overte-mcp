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


async def save_project_impl(body: dict[str, Any]) -> dict[str, Any]:
    """With an area: read it from the world. Without: change only the details of the file."""
    if body.get("area"):
        return await _call("POST", "/library/projects/save", body, timeout=180.0)
    if not body.get("id") or body.get("revision") is None:
        return {
            "status": "error",
            "code": "area_missing",
            "message": "Give an area to save, or item_id and revision to change the details.",
        }
    keep = ("name", "description", "notes", "tags", "revision")
    fields = {k: body[k] for k in keep if k in body}
    return await _call("PUT", f"/library/projects/{quote(body['id'], safe='')}", fields)


async def browse_places_impl(rating: str) -> dict[str, Any]:
    return await _call("GET", f"/places?rating={quote(rating, safe='')}")
