"""Prop catalogue REST routes: list the ready-made props and spawn them through the bridge.

Mounted in http_server.py with app.include_router(router). Helpers that live in http_server
are imported lazily inside the handlers (http_server imports this module at load time). The
catalogue is re-read on every request: it is a small file, and edits show up without a restart.
"""

from __future__ import annotations

import datetime
import logging
import math
from typing import Any

from fastapi import APIRouter, HTTPException

from .bridge_hub import hub
from .models import PropSpawnInput
from .props import Prop, PropPart, load_catalogue

logger = logging.getLogger(__name__)
router = APIRouter()

_TEMP_LIFETIME_S = 3600


def _quat_yaw(deg: float) -> tuple[float, float, float, float]:
    h = math.radians(deg) / 2
    return (0.0, math.sin(h), 0.0, math.cos(h))


def _quat_mul(a: tuple, b: tuple) -> tuple[float, float, float, float]:
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
        aw * bw - ax * bx - ay * by - az * bz,
    )


def part_rotation(yaw: float, part: PropPart) -> tuple[float, float, float, float]:
    """q = q_yaw(prop yaw + part yaw) * q_pitch(X) * q_roll(Z), as (x, y, z, w)."""
    ph = math.radians(part.pitch) / 2
    rh = math.radians(part.roll) / 2
    q_pitch = (math.sin(ph), 0.0, 0.0, math.cos(ph))
    q_roll = (0.0, 0.0, math.sin(rh), math.cos(rh))
    return _quat_mul(_quat_mul(_quat_yaw(yaw + part.yaw), q_pitch), q_roll)


def part_properties(
    prop: Prop,
    part: PropPart,
    index: int,
    base: tuple[float, float, float],
    req: PropSpawnInput,
) -> dict[str, Any]:
    """Overte entity properties for one part, in the documented merge order."""
    from .http_server import _rgb01_to_overte, _rotate_vector, _served_script_url

    ox, oy, oz = _rotate_vector(_quat_yaw(req.yaw), tuple(part.offset))
    qx, qy, qz, qw = part_rotation(req.yaw, part)
    name = req.name or prop.name
    props: dict[str, Any] = {
        "type": part.type,
        "name": f"{name} #{index}" if len(prop.parts) > 1 else name,
        "position": {"x": base[0] + ox, "y": base[1] + oy, "z": base[2] + oz},
        "rotation": {"x": qx, "y": qy, "z": qz, "w": qw},
        "dimensions": dict(zip("xyz", part.dimensions, strict=True)),
    }
    color = req.color if (prop.recolorable and req.color is not None) else part.color
    if color is not None:
        props["color"] = _rgb01_to_overte(color)
    props.update(part.properties)
    if part.script:
        props["script"] = _served_script_url(part.script)
    if part.server_script:
        props["serverScripts"] = _served_script_url(part.server_script)
    if not req.permanent:
        props["lifetime"] = _TEMP_LIFETIME_S
    return props


@router.get("/api/overte/props")
async def list_props() -> dict[str, Any]:
    """The prop catalogue. Needs no bridge."""
    props, errors = load_catalogue()
    return {
        "status": "success",
        "props": [p.model_dump() for p in props],
        "errors": errors,
        "categories": sorted({p.category for p in props}),
    }


async def _resolve_base(req: PropSpawnInput) -> tuple[float, float, float]:
    from .http_server import _rotate_vector, _send_ws_command

    if req.position is not None:
        if len(req.position) != 3:
            raise HTTPException(status_code=400, detail="position needs 3 values")
        return (req.position[0], req.position[1], req.position[2])
    if not hub.has("interface"):
        raise HTTPException(
            status_code=400,
            detail="position_required: the bridge runs headless (agent mode), there is no avatar to place the prop in front of.",
        )
    res = await _send_ws_command("get_avatar", {})
    if not res or res.get("status") != "success":
        raise HTTPException(
            status_code=400, detail="Could not read avatar position to place the prop."
        )
    pos, rot = res["position"], res["orientation"]
    fwd = _rotate_vector((rot["x"], rot["y"], rot["z"], rot["w"]), (0.0, 0.0, -1.0))
    return (
        pos["x"] + fwd[0] * req.forward_distance,
        pos["y"],
        pos["z"] + fwd[2] * req.forward_distance,
    )


@router.post("/api/overte/props/spawn")
async def spawn_prop(req: PropSpawnInput) -> dict[str, Any]:
    """Spawn every part of a catalogue prop. If a part fails, the parts already spawned are
    deleted again and the error names the failed part."""
    from .http_server import _require_bridge, _send_ws_command, _tracked_entities

    _require_bridge()
    props, _errors = load_catalogue()
    prop = next((p for p in props if p.id == req.prop), None)
    if prop is None:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown prop {req.prop!r}. Known: {sorted(p.id for p in props)}",
        )
    if req.color is not None and (
        len(req.color) != 3 or not all(0.0 <= c <= 1.0 for c in req.color)
    ):
        raise HTTPException(status_code=400, detail="color needs 3 values in 0.0-1.0")
    base = await _resolve_base(req)

    entity_ids: list[str] = []
    failure: str | None = None
    for i, part in enumerate(prop.parts):
        properties = part_properties(prop, part, i, base, req)
        res: dict | None = None
        try:
            res = await _send_ws_command("spawn", {"properties": properties})
            if not res or res.get("status") != "success":
                msg = res.get("message", "spawn failed") if res else "WebSocket timeout/error."
                failure = f"Prop {prop.id} part {i} ({part.type}) failed: {msg}."
        except Exception as e:  # bridge dropped mid-spawn: still roll back
            failure = f"Prop {prop.id} part {i} ({part.type}) failed: {e}."
        if failure or res is None:
            break
        eid = res.get("entity_id", "")
        entity_ids.append(eid)
        _tracked_entities[eid] = {
            "id": eid,
            "name": properties["name"],
            "type": part.type,
            "position": list(properties["position"].values()),
            "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        }

    if failure:
        orphaned: list[str] = []
        for eid in entity_ids:
            try:
                undo = await _send_ws_command("delete", {"entity_id": eid})
                ok = bool(undo) and undo.get("status") == "success"
            except Exception:
                ok = False
            if ok:
                _tracked_entities.pop(eid, None)
            else:
                orphaned.append(eid)
        if orphaned:
            failure += f" Rollback incomplete, orphaned entities: {orphaned}."
        else:
            failure += f" Rolled back {len(entity_ids)} spawned part(s)."
        raise HTTPException(status_code=400, detail=failure)

    n = len(prop.parts)
    return {
        "status": "success",
        "source": "live",
        "prop": prop.id,
        "entity_ids": entity_ids,
        "position": {"x": base[0], "y": base[1], "z": base[2]},
        "message": f"Spawned {prop.name} ({n} part{'s' if n != 1 else ''}).",
    }
