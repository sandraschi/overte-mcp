"""MCP tool implementations for zones, scene import, content backups, permissions and
server-script status. Thin calls to this server's own REST API (see world_routes.py);
failures come back as status "error" with the backend's reason, never a made-up success.
"""

import logging
from typing import Any
from urllib.parse import quote

import httpx

from . import _error_response
from .entities import _LOCAL_API

logger = logging.getLogger(__name__)


async def _call(
    method: str, path: str, json_body: dict[str, Any] | None = None, timeout: float = 30.0
) -> dict[str, Any]:
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            r = await client.request(method, f"{_LOCAL_API}{path}", json=json_body)
        if r.status_code == 200:
            return r.json()
        try:
            detail = r.json().get("detail", r.text)
        except Exception:
            detail = r.text
        logger.warning("Backend %s %s returned HTTP %s: %s", method, path, r.status_code, detail)
        return _error_response("backend", detail if isinstance(detail, str) else str(detail))
    except Exception as e:
        logger.exception("Backend %s %s failed", method, path)
        return _error_response("backend_unreachable", f"overte-mcp backend unreachable: {e}")


async def spawn_zone_impl(body: dict[str, Any]) -> dict[str, Any]:
    return await _call("POST", "/zone", body)


async def import_scene_impl(body: dict[str, Any]) -> dict[str, Any]:
    return await _call("POST", "/scene/import", body, timeout=300.0)


async def list_content_backups_impl() -> dict[str, Any]:
    return await _call("GET", "/content/backups")


async def create_content_backup_impl(name: str) -> dict[str, Any]:
    return await _call("POST", "/content/backups", {"name": name}, timeout=90.0)


async def restore_content_backup_impl(backup_id: str, confirm: bool) -> dict[str, Any]:
    return await _call(
        "POST", f"/content/backups/{quote(backup_id)}/restore", {"confirm": confirm}, timeout=90.0
    )


async def delete_content_backup_impl(backup_id: str) -> dict[str, Any]:
    return await _call("DELETE", f"/content/backups/{quote(backup_id)}")


async def get_permissions_impl() -> dict[str, Any]:
    return await _call("GET", "/permissions")


async def set_permissions_impl(rank: str, permissions: dict[str, bool]) -> dict[str, Any]:
    return await _call("POST", "/permissions", {"rank": rank, "permissions": permissions})


async def script_status_impl(entity_id: str) -> dict[str, Any]:
    return await _call("GET", f"/entity/{quote(entity_id)}/script-status")
