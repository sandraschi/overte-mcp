"""Save an area of the live world as a project file (format: library.py).

`select` picks entities from a search, `build` turns their full properties into project objects,
`save_area` reads them through the bridge. Whatever cannot be saved is listed with a reason.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections.abc import Iterable
from typing import Any, Self
from urllib.parse import unquote, urlsplit

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, model_validator

from .bridge_hub import hub
from .library import MAX_OBJECTS, OVERTE_RESERVED, Library, LibraryError, check_id, is_url
from .library_routes import http_error, project_summary
from .world_routes import NO_BRIDGE

router = APIRouter()
ANCHOR = "xr-project:"  # name prefix of the invisible root of a spawned copy
PAGE = 25
MAX_AREA_RADIUS = 250.0
CHILD_MARGIN = 50.0  # children this far outside the area are still found

# Properties of the original entity that a copy must not carry.
_INSTANCE = {
    "lifetime", "velocity", "acceleration", "actionData", "scriptTimestamp", "originalTextures",
    "certificateID", "certificateType", "staticCertificateVersion",
}  # fmt: skip
# Old names Overte still reports next to the real property.
_ALIASES = {"isFacingAvatar", "ignoreForCollisions", "collidesWith", "collisionWillMove"}
# These point at other entities by id; the id means nothing in a copy.
_LINKS = {
    "portalExitID", "renderWithZones", "xNNeighborID", "yNNeighborID", "zNNeighborID",
    "xPNeighborID", "yPNeighborID", "zPNeighborID",
}  # fmt: skip
_NIL = "{00000000-0000-0000-0000-000000000000}"
_KIND = {
    "Box": "box", "Sphere": "sphere", "Light": "light", "Text": "text", "Image": "image",
    "Web": "web", "Model": "model", "Empty": "group",
}  # fmt: skip
_SHAPE = {
    "Cube": "box", "Sphere": "sphere", "Cylinder": "cylinder", "Cone": "cone", "Torus": "torus",
}  # fmt: skip
_URL_FIELD = {"model": "modelURL", "image": "imageURL", "web": "sourceUrl"}
_NO_BODY = {"Light", "Zone", "ParticleEffect", "ProceduralParticleEffect", "Sound", "Material"}
_LOOPBACK = re.compile(r"https?://(?:127\.0\.0\.1|localhost|\[::1\])(?::\d+)?[^\s\"']*")
_FILE_OR_ATP = re.compile(r"(?:file|atp):/[^\s\"']*")


class Area(BaseModel):
    min: tuple[float, float] = Field(description="Smallest X and Z")
    max: tuple[float, float] = Field(description="Largest X and Z")
    y_min: float = -10.0
    y_max: float = 50.0

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        numbers = (*self.min, *self.max, self.y_min, self.y_max)
        if not all(math.isfinite(n) for n in numbers):
            raise ValueError("the area needs finite numbers")
        if self.min[0] > self.max[0] or self.min[1] > self.max[1] or self.y_min > self.y_max:
            raise ValueError("min must not be larger than max")
        if self.radius() > MAX_AREA_RADIUS:
            raise ValueError(f"the area is too large (over {MAX_AREA_RADIUS:g} m from its centre)")
        return self

    def center(self) -> dict[str, float]:
        return {
            "x": (self.min[0] + self.max[0]) / 2,
            "y": (self.y_min + self.y_max) / 2,
            "z": (self.min[1] + self.max[1]) / 2,
        }

    def radius(self) -> float:
        c = self.center()
        return math.hypot(self.max[0] - c["x"], self.y_max - c["y"], self.max[1] - c["z"])

    def contains(self, p: dict[str, float]) -> bool:
        return (
            self.min[0] <= p["x"] <= self.max[0]
            and self.min[1] <= p["z"] <= self.max[1]
            and self.y_min <= p["y"] <= self.y_max
        )


class ProjectSaveInput(BaseModel):
    area: Area
    id: str | None = Field(None, description="File id. Not needed for a dry run.")
    name: str | None = None
    description: str | None = None
    notes: str | None = None
    tags: list[str] | None = None
    revision: int | None = Field(None, description="Revision being replaced; omit to create.")
    exclude: list[str] = Field(default_factory=list, description="Entity ids to leave out")
    include_zones: bool = False
    dry_run: bool = False


# -- Selection ------------------------------------------------------------------------------


def _vector(v: Any, keys: Iterable[str] = "xyz") -> list[float] | None:
    """[x, y, z] from Overte's {"x", "y", "z"}, or None if any number is missing or odd."""
    if not isinstance(v, dict):
        return None
    out: list[float] = []
    for k in keys:
        n = v.get(k)
        if not isinstance(n, int | float) or isinstance(n, bool) or not math.isfinite(n):
            return None
        out.append(float(n))
    return out


def select(
    items: list[dict[str, Any]],
    area: Area,
    *,
    exclude: set[str] | frozenset[str] = frozenset(),
    include_zones: bool = False,
) -> list[str]:
    """Ids of the entities whose centre is in the area, each followed by its descendants."""

    def allowed(e: dict[str, Any]) -> bool:
        return (
            e["id"] not in exclude
            and not str(e.get("name") or "").startswith(ANCHOR)
            and (include_zones or e.get("type") != "Zone")
        )

    children: dict[str, list[dict[str, Any]]] = {}
    for e in items:
        children.setdefault(e.get("parentID") or _NIL, []).append(e)
    chosen: dict[str, None] = {}
    for e in items:
        if not (allowed(e) and _vector(e.get("position")) and area.contains(e["position"])):
            continue
        todo = [e]
        while todo:
            cur = todo.pop(0)
            if cur["id"] not in chosen:
                chosen[cur["id"]] = None
                todo = [c for c in children.get(cur["id"], []) if allowed(c)] + todo
    return list(chosen)


# -- The file -------------------------------------------------------------------------------


def _rotate(q: list[float], v: list[float]) -> list[float]:
    x, y, z, w = q
    tx, ty, tz = 2 * (y * v[2] - z * v[1]), 2 * (z * v[0] - x * v[2]), 2 * (x * v[1] - y * v[0])
    return [
        v[0] + w * tx + y * tz - z * ty,
        v[1] + w * ty + z * tx - x * tz,
        v[2] + w * tz + x * ty - y * tx,
    ]


def _rotation(v: Any) -> list[float]:
    """Unit quaternion; the wire rounds, so it is normalised again."""
    q = _vector(v, "xyzw") or [0.0, 0.0, 0.0, 1.0]
    n = math.sqrt(sum(c * c for c in q))
    return [c / n for c in q] if n > 0.5 else [0.0, 0.0, 0.0, 1.0]


def _box(e: dict[str, Any]) -> tuple[list[float], list[float]]:
    """Corners of the world-aligned box around an entity."""
    pos, dims = _vector(e["position"]) or [0.0] * 3, _vector(e.get("dimensions")) or [0.0] * 3
    q = _rotation(e.get("rotation"))
    reg = _vector(e.get("registrationPoint")) or [0.5] * 3
    off = _rotate(q, [(0.5 - r) * d for r, d in zip(reg, dims, strict=True)])
    half = [0.0, 0.0, 0.0]
    for i in range(3):
        side = [0.0, 0.0, 0.0]
        side[i] = dims[i] / 2
        half = [h + abs(c) for h, c in zip(half, _rotate(q, side), strict=True)]
    mid = [p + o for p, o in zip(pos, off, strict=True)]
    return (
        [m - h for m, h in zip(mid, half, strict=True)],
        [m + h for m, h in zip(mid, half, strict=True)],
    )


def _round(v: list[float]) -> list[float]:
    return [round(n, 5) + 0.0 for n in v]


def _slug(name: str, fallback: str, taken: set[str]) -> str:
    def clean(text: str) -> str:
        text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
        return re.sub(r"[^a-z0-9]+", "-", text)[:56].strip("-")

    base = clean(name) or clean(fallback) or "object"
    try:
        check_id(base)
    except LibraryError:
        base = f"{clean(fallback) or 'object'}-{base}"
    out, n = base, 2
    while out in taken:
        out, n = f"{base}-{n}", n + 1
    taken.add(out)
    return out


def _portable(value: Any, origin: str | None) -> Any:
    """URLs of this server's own depots as depot:<kind>/<file>, anywhere inside a value."""
    if isinstance(value, dict):
        return {k: _portable(v, origin) for k, v in value.items()}
    if isinstance(value, list):
        return [_portable(v, origin) for v in value]
    if not isinstance(value, str) or not origin or not value.startswith("http"):
        return value
    try:
        url, own = urlsplit(value), urlsplit(origin)
        same = url.port == own.port and url.hostname in {own.hostname, "127.0.0.1", "localhost"}
    except ValueError:
        return value
    m = re.fullmatch(r"/(models|textures)/([^/]+)|/api/overte/(scripts)/([^/]+)/raw", url.path)
    if not (same and m):
        return value
    ref = f"depot:{m[1] or m[3]}/{unquote(m[2] or m[4])}"
    return ref if is_url(ref) else value


def _empty(v: Any) -> bool:
    return v is None or v == "" or v == [] or v == {}


def _object(e: dict[str, Any], origin: str | None, notes: list[str]) -> dict[str, Any]:
    """Everything but id, parent and position. Raises ValueError with the reason."""
    host = e.get("entityHostType")
    if host == "avatar" or e.get("avatarEntity"):
        raise ValueError("worn by an avatar, not part of the world")
    if host == "local" or e.get("localEntity"):
        raise ValueError("exists in one client only")
    if _vector(e.get("position")) is None:
        raise ValueError("Overte gave no usable position")
    size = _vector(e.get("dimensions"))
    if size is None or min(size) <= 0:
        raise ValueError("Overte gave no usable size")
    etype = str(e.get("type"))
    name = str(e.get("name") or "")
    label = f"'{name or etype}'"
    kind = _KIND.get(etype) or (_SHAPE.get(str(e.get("shape"))) if etype == "Shape" else None)
    kind = kind or f"overte:{etype}"
    obj: dict[str, Any] = {"kind": kind}
    if name:
        obj["name"] = name[:200]
    obj["size"] = [max(round(n, 5), 1e-5) for n in size]
    color = _vector(e.get("color"), ("red", "green", "blue"))
    if color:
        obj["color"] = [round(min(max(c / 255, 0), 1), 4) for c in color]
    if e.get("text"):
        obj["text"] = str(e["text"])[:20_000]
    if kind in _URL_FIELD:
        url = _portable(e.get(_URL_FIELD[kind]), origin)
        url = url.replace(" ", "%20") if isinstance(url, str) and url[:6] != "depot:" else url
        if not is_url(url):
            raise ValueError(f"its {kind} address is empty, hidden or of an unsupported kind")
        obj["url"] = url
    for theirs, ours in (("script", "script"), ("serverScripts", "server_script")):
        script = e.get(theirs)
        if not script:
            continue
        script = _portable(script, origin)
        if is_url(script):
            obj[ours] = script
        else:
            notes.append(f"{label}: its {theirs} holds code instead of an address; not saved.")
    if not _empty(e.get("privateUserData")):
        notes.append(f"{label}: its private user data is not saved.")
    links = sorted(k for k in _LINKS if not _empty(e.get(k)) and e[k] != _NIL)
    if links:
        notes.append(f"{label}: links to other objects are not saved ({', '.join(links)}).")

    drop = OVERTE_RESERVED | _INSTANCE | _ALIASES | _LINKS | {"privateUserData"}
    if etype != "PolyLine":
        drop = drop | {"faceCamera"}  # old name of billboardMode everywhere else
    if etype == "Image":
        drop = drop | {"textures"}  # old name of imageURL
    if kind in _SHAPE.values():
        drop = drop | {"shape"}
    extra = {
        k: _portable(v, origin)
        for k, v in e.items()
        if k not in drop and not _empty(v) and (not k.startswith("local") or k == "localOnly")
    }
    if extra.get("parentJointIndex") == 65535:  # Overte's "no joint"
        del extra["parentJointIndex"]
    if extra:
        obj["overte"] = extra
    return obj


def _strings(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    values = value.values() if isinstance(value, dict) else value if isinstance(value, list) else []
    return [s for v in values for s in _strings(v)]


def build(entities: list[dict[str, Any]], *, origin: str | None = None) -> dict[str, Any]:
    """`objects` and `bounds` for the file, plus left_out, notes and scripts for the user.

    `origin` is this server's address as the domain sees it, e.g. http://127.0.0.1:11110."""
    notes: list[str] = []
    left_out: list[dict[str, str]] = []
    kept: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {}
    for e in entities:
        try:
            kept[e["id"]] = (e, _object(e, origin, notes))
        except ValueError as why:
            left_out.append(
                {
                    "id": e["id"],
                    "name": str(e.get("name") or ""),
                    "type": str(e.get("type")),
                    "reason": str(why),
                }
            )
    result: dict[str, Any] = {"objects": [], "bounds": [0, 0, 0], "left_out": left_out}
    if kept:
        solid = [e for e, _ in kept.values() if e.get("type") not in _NO_BODY]
        boxes = [_box(e) for e in solid] or [
            (p, p) for e, _ in kept.values() if (p := _vector(e["position"]))
        ]
        low = [min(b[0][i] for b in boxes) for i in range(3)]
        high = [max(b[1][i] for b in boxes) for i in range(3)]
        zero = [(low[0] + high[0]) / 2, low[1], (low[2] + high[2]) / 2]
        result["bounds"] = _round([h - lo for lo, h in zip(low, high, strict=True)])
        taken: set[str] = set()
        ids = {
            eid: _slug(str(e.get("name") or ""), e["type"], taken) for eid, (e, _) in kept.items()
        }
        for eid, (e, obj) in kept.items():
            parent = e.get("parentID")
            at = _vector(e.get("localPosition")) if parent in ids else None
            if at is None:  # top level, or its parent is not in the project
                parent = None
                world = _vector(e["position"]) or zero
                at = [p - o for p, o in zip(world, zero, strict=True)]
                obj.get("overte", {}).pop("parentJointIndex", None)
            turn = _rotation(e.get("localRotation") if parent else e.get("rotation"))
            head = {
                "id": ids[eid],
                "parent": ids[parent] if parent else None,
                "position": _round(at),
                "rotation": [round(c, 6) + 0.0 for c in turn],
            }
            result["objects"].append({**head, **{k: v for k, v in obj.items() if v != {}}})
    texts = _strings(result["objects"])
    here = sorted({u for t in texts for u in _LOOPBACK.findall(t)})
    if here:
        notes.append(f"Only works on this computer: {', '.join(here[:5])}{_more(here)}.")
    bound = sorted({u for t in texts for u in _FILE_OR_ATP.findall(t)})
    if bound:
        notes.append(f"Only works in this domain or here: {', '.join(bound[:5])}{_more(bound)}.")
    result["scripts"] = sorted(
        {o[k] for o in result["objects"] for k in ("script", "server_script") if k in o}
    )
    result["notes"] = notes
    return result


def _more(found: list[str]) -> str:
    return f" and {len(found) - 5} more" if len(found) > 5 else ""


# -- Reading the world ----------------------------------------------------------------------


def _own_origin() -> str:
    from .http_server import _served_script_url

    url = urlsplit(_served_script_url("x"))
    return f"{url.scheme}://{url.netloc}"


async def _ask(action: str, payload: dict[str, Any], timeout: float) -> dict[str, Any]:
    res = await hub.send(action, payload, timeout=timeout)
    if res and res.get("status") == "success":
        return res
    if res and res.get("code") == "unknown_action":
        raise HTTPException(
            status_code=409,
            detail="The bridge running in Overte is older than 2.4.0 and cannot read whole areas. "
            "To update it, restart the assignment-client (or reload the bridge script in Interface).",
        )
    why = res.get("message") if res else "no answer in time"
    raise HTTPException(status_code=400, detail=f"Reading the world failed: {why}")


async def read_area(req: ProjectSaveInput) -> dict[str, Any]:
    if not hub.connected():
        raise HTTPException(status_code=503, detail=NO_BRIDGE)
    found = await _ask(
        "find_nearby",
        {
            "position": req.area.center(),
            "radius": req.area.radius() + CHILD_MARGIN,
            "full_detail": True,
        },
        timeout=15.0,
    )
    ids = select(
        found["items"], req.area, exclude=set(req.exclude), include_zones=req.include_zones
    )
    if not ids:
        raise HTTPException(status_code=422, detail="Nothing to save in that area.")
    if len(ids) > MAX_OBJECTS:
        raise HTTPException(
            status_code=422,
            detail=f"{len(ids)} objects in that area; a project holds at most {MAX_OBJECTS}.",
        )
    entities: list[dict[str, Any]] = []
    missing: set[str] = set()
    can_view_urls = True
    for i in range(0, len(ids), PAGE):
        page = await _ask("read_entities", {"ids": ids[i : i + PAGE]}, timeout=15.0)
        entities += page["entities"]
        missing |= set(page["missing"])
        can_view_urls = can_view_urls and page.get("can_view_urls", True)
    # Checked after the reads, so that an old bridge is told to restart first.
    if found.get("settled") is not True:
        raise HTTPException(
            status_code=503, detail="The area is still loading from the domain; try again shortly."
        )
    result = build(entities, origin=_own_origin())
    light = {e["id"]: e for e in found["items"]}
    result["left_out"] += [
        {
            "id": m,
            "name": str(light[m].get("name") or ""),
            "type": str(light[m].get("type")),
            "reason": "it disappeared while being read",
        }
        for m in sorted(missing)
    ]
    if not can_view_urls:
        result["notes"].insert(
            0,
            "The bridge may not view asset addresses in this domain, so addresses are missing.",
        )
    result["members"] = [
        {k: light[e["id"]].get(k) for k in ("id", "name", "type")} for e in entities
    ]
    return result


@router.post("/api/overte/library/projects/save")
async def save_area(req: ProjectSaveInput) -> dict[str, Any]:
    """Save an area as a project, or with dry_run only report what would be saved."""
    if not req.dry_run and not req.id:
        raise HTTPException(status_code=422, detail="An id is needed to save.")
    read = await read_area(req)
    report = {k: read[k] for k in ("members", "left_out", "notes", "scripts", "bounds")}
    if req.dry_run:
        return {"status": "success", "dry_run": True, **report}
    if not read["objects"]:
        raise HTTPException(status_code=422, detail="None of the objects there can be saved.")
    given = req.model_dump(include={"name", "description", "notes", "tags"}, exclude_none=True)
    try:
        item = Library().save(
            "projects",
            str(req.id),
            {**given, "bounds": read["bounds"], "objects": read["objects"]},
            req.revision,
        )
    except LibraryError as e:
        raise http_error(e) from e
    return {
        "status": "success",
        "dry_run": False,
        "item": project_summary(item),
        "message": f"Saved '{item['name']}' with {len(item['objects'])} objects.",
        **report,
    }
