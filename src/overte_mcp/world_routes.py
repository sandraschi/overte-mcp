"""World-building and domain-admin REST routes added 2026-12-05.

Zones/skyboxes, scene import, the domain's own content backups, standard-rank permissions
and server-script status. Kept out of http_server.py so that file stops growing; it is
mounted there with app.include_router(router).
"""

from __future__ import annotations

import copy
import logging
import re
from typing import Any

import httpx
from fastapi import APIRouter, HTTPException

from . import domain_admin as da
from .bridge_hub import hub
from .models import (
    PERMISSION_FLAGS,
    STANDARD_RANKS,
    ContentBackupCreateInput,
    ContentBackupRestoreInput,
    PermissionsSetInput,
    SceneImportInput,
    ZoneSpawnInput,
)

logger = logging.getLogger(__name__)
router = APIRouter()

NO_BRIDGE = (
    "bridge_not_connected: no Overte bridge is connected (overte_bridge_install for headless, "
    "or load the bridge in Interface)."
)


def _need_bridge() -> None:
    if not hub.connected():
        raise HTTPException(status_code=503, detail=NO_BRIDGE)


async def _bridge(
    action: str, payload: dict[str, Any], what: str, timeout: float = 5.0
) -> dict[str, Any]:
    res = await hub.send(action, payload, timeout=timeout)
    if not res or res.get("status") != "success":
        msg = res.get("message", f"{what} failed") if res else "bridge timeout/error"
        raise HTTPException(status_code=400, detail=f"{what}: {msg}")
    return res


# -- Zones / skybox -----------------------------------------------------------------------


def zone_properties(req: ZoneSpawnInput) -> dict[str, Any]:
    if len(req.position) != 3 or len(req.dimensions) != 3:
        raise HTTPException(status_code=400, detail="position and dimensions need 3 values")
    props: dict[str, Any] = {
        "type": "Zone",
        "name": req.name,
        "position": da.vec3(req.position),
        "dimensions": da.vec3(req.dimensions),
        "shapeType": "box",
        "skyboxMode": "enabled",
        "skybox": {"color": da.rgb01(req.skybox_color)},
        "keyLightMode": "enabled",
        "keyLight": {
            "color": da.rgb01(req.key_light_color),
            "intensity": req.key_light_intensity,
            "direction": da.vec3(req.key_light_direction),
        },
        "hazeMode": "enabled" if req.haze else "disabled",
    }
    if req.skybox_url:
        props["skybox"]["url"] = req.skybox_url
    ambient_url = req.ambient_url or req.skybox_url
    if req.ambient_intensity is not None or ambient_url:
        props["ambientLightMode"] = "enabled"
        props["ambientLight"] = {}
        if req.ambient_intensity is not None:
            props["ambientLight"]["ambientIntensity"] = req.ambient_intensity
        if ambient_url:
            props["ambientLight"]["ambientURL"] = ambient_url
    else:
        props["ambientLightMode"] = "inherit"
    if req.extra_properties:
        props.update(req.extra_properties)
    return props


@router.post("/api/overte/zone")
async def post_zone(req: ZoneSpawnInput):
    """Create a Zone entity: skybox (image or color), sun, ambient light, haze."""
    _need_bridge()
    props = zone_properties(req)
    res = await _bridge("spawn", {"properties": props}, "zone spawn")
    return {
        "status": "success",
        "source": "live",
        "bridge_mode": res.get("mode"),
        "entity_id": res.get("entity_id"),
        "properties": props,
        "message": "Zone created; its skybox and lighting apply to visitors inside it.",
    }


# -- Scene import ---------------------------------------------------------------------------

# Properties Overte reports but does not accept (or should not copy) on creation.
_READ_ONLY = {
    "id",
    "created",
    "age",
    "ageAsText",
    "lastEdited",
    "lastEditedBy",
    "clientOnly",
    "avatarEntity",
    "localEntity",
    "entityHostType",
    "owningAvatarID",
    "queryAACube",
    "boundingBox",
    "naturalDimensions",
    "naturalPosition",
    "renderInfo",
    "cloneOriginID",
    "simulationOwner",
}


def plan_import(
    entities: list[dict[str, Any]], offset: list[float], name_prefix: str | None
) -> list[tuple[str | None, str | None, dict[str, Any]]]:
    """Order entities parents-first and prepare their properties.

    Returns (old_id, old_parent_id_within_set, properties). `offset` shifts world `position`
    values; parent-relative `localPosition` values are left alone. Raises on a parent cycle."""
    ids = {e.get("id") for e in entities if e.get("id")}
    by_id = {e["id"]: e for e in entities if e.get("id")}
    ordered: list[dict[str, Any]] = []
    state: dict[str, int] = {}  # 1 = visiting, 2 = done

    def visit(e: dict[str, Any]) -> None:
        eid = e.get("id")
        if eid:
            if state.get(eid) == 2:
                return
            if state.get(eid) == 1:
                raise HTTPException(status_code=400, detail=f"parent cycle at entity {eid}")
            state[eid] = 1
        parent = e.get("parentID")
        if parent in ids and parent != eid:
            visit(by_id[parent])
        if eid:
            state[eid] = 2
        ordered.append(e)

    for e in entities:
        visit(e)

    plan = []
    for e in ordered:
        props = {k: copy.deepcopy(v) for k, v in e.items() if k not in _READ_ONLY}
        parent = e.get("parentID")
        in_set = parent if parent in ids else None
        if in_set:
            props.pop("parentID", None)  # filled in with the new id at creation time
            if "localPosition" in props:
                props.pop("position", None)
        pos = props.get("position")
        if isinstance(pos, dict) and len(offset) == 3:
            props["position"] = {
                "x": pos.get("x", 0) + offset[0],
                "y": pos.get("y", 0) + offset[1],
                "z": pos.get("z", 0) + offset[2],
            }
        if name_prefix:
            props["name"] = f"{name_prefix}{props.get('name', '')}"
        if not props.get("type"):
            raise HTTPException(
                status_code=400, detail=f"entity {e.get('id') or e.get('name')} has no type"
            )
        plan.append((e.get("id"), in_set, props))
    return plan


async def _load_scene(req: SceneImportInput) -> list[dict[str, Any]]:
    if req.entities is not None:
        return req.entities
    if not req.url:
        raise HTTPException(status_code=400, detail="give entities or url")
    if not re.match(r"^https?://", req.url):
        raise HTTPException(status_code=400, detail="url must be http(s)")
    try:
        async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as c:
            r = await c.get(req.url)
            r.raise_for_status()
            data = r.json()
    except Exception as e:
        raise HTTPException(
            status_code=502, detail=f"could not load scene from {req.url}: {e}"
        ) from e
    ents = data.get("Entities") if isinstance(data, dict) else data
    if not isinstance(ents, list):
        raise HTTPException(
            status_code=400, detail='scene JSON must be a list or {"Entities": [...]}'
        )
    return ents


@router.post("/api/overte/scene/import")
async def post_scene_import(req: SceneImportInput):
    """Create a set of entities (list or Overte export), keeping parent/child links."""
    _need_bridge()
    entities = await _load_scene(req)
    if not entities:
        raise HTTPException(status_code=400, detail="scene is empty")
    plan = plan_import(entities, req.offset, req.name_prefix)
    new_ids: dict[str, str] = {}
    created: list[dict[str, Any]] = []
    for old_id, parent_old, props in plan:
        if parent_old:
            props["parentID"] = new_ids[parent_old]
        try:
            res = await _bridge(
                "spawn", {"properties": props}, f"import of {props.get('name') or props['type']}"
            )
        except HTTPException as e:
            # Report what was created so far; the caller can delete it.
            raise HTTPException(
                status_code=e.status_code,
                detail={"error": e.detail, "created": created},
            ) from e
        nid = res.get("entity_id", "")
        if old_id:
            new_ids[old_id] = nid
        created.append(
            {"old_id": old_id, "entity_id": nid, "name": props.get("name"), "type": props["type"]}
        )
    return {
        "status": "success",
        "source": "live",
        "count": len(created),
        "entities": created,
        "message": f"Imported {len(created)} entities.",
    }


# -- Domain content backups (the domain-server's own archives) ------------------------------

_BACKUP_ID = re.compile(r"^[A-Za-z0-9_.\-]+\.zip$")


def _check_backup_id(backup_id: str) -> None:
    if not _BACKUP_ID.match(backup_id):
        raise HTTPException(status_code=400, detail="invalid backup id")


@router.get("/api/overte/content/backups")
async def list_content_backups():
    """The domain-server's content archives (entities, asset mappings, content settings)."""
    data = (await da.request("GET", "/api/backups")).json()
    backups = sorted(
        data.get("backups", []), key=lambda b: b.get("createdAtMillis", 0), reverse=True
    )
    return {
        "status": "success",
        "source": "live",
        "backups": backups,
        "count": len(backups),
        "recovery": data.get("status", {}),
        "installed_content": data.get("installed_content", {}),
    }


@router.post("/api/overte/content/backups")
async def create_content_backup(req: ContentBackupCreateInput):
    if not re.match(r"^[A-Za-z0-9_\-]{1,64}$", req.name):
        raise HTTPException(status_code=400, detail="name: 1-64 letters, digits, - or _")
    await da.request("POST", "/api/backups", data={"name": req.name}, timeout=60.0)
    data = (await da.request("GET", "/api/backups")).json()
    mine = [
        b for b in data.get("backups", []) if b.get("isManualBackup") and b.get("name") == req.name
    ]
    if not mine:
        raise HTTPException(
            status_code=502, detail="domain-server accepted the backup but it is not listed"
        )
    newest = max(mine, key=lambda b: b.get("createdAtMillis", 0))
    return {"status": "success", "source": "live", "backup": newest}


@router.post("/api/overte/content/backups/{backup_id}/restore")
async def restore_content_backup(backup_id: str, req: ContentBackupRestoreInput):
    """Replace the domain's live content with a backup. Requires confirm=true."""
    _check_backup_id(backup_id)
    if not req.confirm:
        raise HTTPException(
            status_code=400,
            detail="confirm_required: restoring replaces the domain's current content; pass confirm=true",
        )
    installed = await da.restore_and_verify(backup_id)
    return {
        "status": "success",
        "source": "live",
        "backup_id": backup_id,
        "installed_content": installed,
        "message": "Restored: the domain reports the backup as its installed content.",
    }


@router.delete("/api/overte/content/backups/{backup_id}")
async def delete_content_backup(backup_id: str):
    _check_backup_id(backup_id)
    await da.request("DELETE", f"/api/backups/{backup_id}")
    return {"status": "success", "source": "live", "deleted": backup_id}


# -- Permissions (standard ranks) -----------------------------------------------------------


def _std_rows(values: dict[str, Any]) -> list[dict[str, Any]]:
    rows = (values.get("security") or {}).get("standard_permissions") or []
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


@router.get("/api/overte/permissions")
async def get_permissions():
    values = await da.read_values(da.SETTINGS)
    rows = _std_rows(values)
    out = {}
    for r in rows:
        rank = r.get("permissions_id")
        out[rank] = {f: bool(r.get(f, False)) for f in PERMISSION_FLAGS}
    return {"status": "success", "source": "live", "standard": out}


@router.post("/api/overte/permissions")
async def set_permissions(req: PermissionsSetInput):
    if req.rank not in STANDARD_RANKS:
        raise HTTPException(status_code=400, detail=f"rank must be one of {list(STANDARD_RANKS)}")
    unknown = sorted(set(req.permissions) - set(PERMISSION_FLAGS))
    if unknown:
        raise HTTPException(status_code=400, detail=f"unknown permission flags: {unknown}")
    rows = _std_rows(await da.read_values(da.SETTINGS))
    target: dict[str, Any] | None = next(
        (r for r in rows if r.get("permissions_id") == req.rank), None
    )
    if target is None:
        target = {"permissions_id": req.rank}
        rows.append(target)
    before = {f: bool(target.get(f, False)) for f in req.permissions}
    target.update(req.permissions)

    def applied(values: dict[str, Any]) -> bool:
        row = next((r for r in _std_rows(values) if r.get("permissions_id") == req.rank), {})
        return all(bool(row.get(f, False)) == v for f, v in req.permissions.items())

    await da.write_and_verify(
        da.SETTINGS, {"security": {"standard_permissions": rows}}, applied, "permissions"
    )
    return {
        "status": "success",
        "source": "live",
        "rank": req.rank,
        "before": before,
        "after": dict(req.permissions),
    }


# -- Server entity script status ------------------------------------------------------------


@router.get("/api/overte/entity/{entity_id}/script-status")
async def get_script_status(entity_id: str):
    """Run state and last error of an entity's server script (serverScripts), as the
    entity-script-server reports it. Client scripts run in each visitor's Interface and have
    no central status.

    Needs the Interface bridge: Overte's getServerScriptStatus crashes headless agents
    (no EntityScriptClient there), so the agent bridge is never asked."""
    _need_bridge()
    if not hub.has("interface"):
        raise HTTPException(
            status_code=409,
            detail=(
                "needs_interface_bridge: Overte only answers server-script status to the desktop "
                "client (agents lack EntityScriptClient and crash on this call). Load "
                "/bridge/overte-mcp-bridge.js in Interface, or check liveness another way, e.g. "
                "a server script that writes a heartbeat into userData."
            ),
        )
    res = await _bridge(
        "server_script_status", {"entity_id": entity_id}, "server script status", timeout=10.0
    )
    return {
        "status": "success",
        "source": "live",
        "entity_id": entity_id,
        "is_running": res.get("is_running"),
        "script_status": res.get("script_status"),
        "error": res.get("error_info") or None,
    }
