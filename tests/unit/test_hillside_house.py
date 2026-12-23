"""The hillside house in models/hillside-house: files present, placed right, walkable.

This checks the exported files only. It proves nothing about how Overte renders them.
"""

import json
import struct
from pathlib import Path

import pytest

from overte_mcp.world_routes import plan_import

HOUSE = Path(__file__).resolve().parents[2] / "models" / "hillside-house"
BASE = "http://127.0.0.1:11110/models/hillside-house/"
ENTITIES = json.loads((HOUSE / "scene.json").read_text(encoding="utf-8"))["Entities"]
MODELS = [e for e in ENTITIES if e["type"] == "Model"]


def glb_json(path: Path) -> dict:
    raw = path.read_bytes()
    assert raw[:4] == b"glTF"
    return json.loads(raw[20 : 20 + struct.unpack("<I", raw[12:16])[0]])


def local(url: str) -> Path:
    assert url.startswith(BASE)
    return HOUSE / url.removeprefix(BASE)


def test_scene_is_importable():
    plan = plan_import(ENTITIES, [0.0, 50.0, -300.0], None)
    assert len(plan) == len(ENTITIES)
    assert len(ENTITIES) <= 40
    assert all(p[2]["name"].startswith("House: ") for p in plan)


def test_every_referenced_file_exists():
    urls = [e[k] for e in MODELS for k in ("modelURL", "compoundShapeURL") if k in e]
    zone = next(e for e in ENTITIES if e["type"] == "Zone")
    urls += [zone["skybox"]["url"], zone["ambientLight"]["ambientURL"]]
    for u in urls:
        assert local(u).stat().st_size > 1000, u


@pytest.mark.parametrize("entity", MODELS, ids=lambda e: e["name"])
def test_model_is_placed_at_natural_size(entity):
    """Overte fits a model's bounds to `dimensions` around `position`, so both must equal
    the file's own bounds or the parts drift apart."""
    acc = glb_json(local(entity["modelURL"]))
    boxes = [
        acc["accessors"][p["attributes"]["POSITION"]]
        for m in acc["meshes"]
        for p in m["primitives"]
    ]
    for i, axis in enumerate("xyz"):
        lo, hi = min(b["min"][i] for b in boxes), max(b["max"][i] for b in boxes)
        assert entity["dimensions"][axis] == pytest.approx(hi - lo, abs=0.002)
        assert entity["position"][axis] == pytest.approx((hi + lo) / 2, abs=0.002)


def load_blocks():
    """(axis-aligned blocks, stair ramp corner heights) from the collision OBJ, Y up."""
    groups: dict[str, list[tuple[float, ...]]] = {}
    name = ""
    for line in (HOUSE / "structure-collision.obj").read_text().splitlines():
        assert not line.startswith("#")  # Overte can read comments as unit hints
        kind, *rest = line.split()
        if kind == "g":
            name = rest[0]
            groups[name] = []
        elif kind == "v":
            groups[name].append(tuple(float(v) for v in rest))
    stair = groups.pop("stair")
    boxes = [
        tuple(f(p[i] for p in g) for i in range(3) for f in (min, max)) for g in groups.values()
    ]
    return boxes, stair


def walk(points, y=None):
    """Move a 0.5 m wide, 1.7 m tall body along points (x, z); step up at most 0.3 m."""
    boxes, stair = load_blocks()
    z_low, z_top = max(p[2] for p in stair), min(p[2] for p in stair)
    x0, x1, rise = min(p[0] for p in stair), max(p[0] for p in stair), max(p[1] for p in stair)
    r = 0.25
    if y is None:  # start on the highest block under the first point
        (sx, sz) = points[0]
        y = max(b[3] for b in boxes if b[0] <= sx <= b[1] and b[4] <= sz <= b[5])
    for (ax, az), (bx, bz) in zip(points[:-1], points[1:], strict=True):
        n = max(2, int(max(abs(bx - ax), abs(bz - az)) / 0.04))
        for k in range(n + 1):
            x, z = ax + (bx - ax) * k / n, az + (bz - az) * k / n
            floors = [b[3] for b in boxes if b[0] <= x <= b[1] and b[4] <= z <= b[5]]
            if x0 <= x <= x1 and z_top <= z <= z_low:
                floors.append(rise * (z_low - z) / (z_low - z_top))
            floors = [f for f in floors if y - 0.35 <= f <= y + 0.3]
            assert floors, f"no floor at x={x:.2f} z={z:.2f} from height {y:.2f}"
            y = max(floors)
            for b in boxes:
                hit = b[0] < x + r and b[1] > x - r and b[4] < z + r and b[5] > z - r
                assert not (hit and b[2] < y + 1.7 and b[3] > y + 0.35), (
                    f"blocked at x={x:.2f} z={z:.2f} height={y:.2f} by {b}"
                )
    return y


def test_can_walk_from_the_hillside_to_the_upper_terrace():
    end = walk(
        [
            (8.35, -9.9), (8.35, 0.2), (5.2, 0.2), (5.15, -0.2), (5.15, -5.75), (3.3, -5.75),
            (3.3, -1.4), (-0.15, -1.4), (-0.15, 0.6), (-6.0, 2.0),
        ],
    )  # fmt: skip
    assert end == pytest.approx(3.1, abs=0.05)


def test_can_walk_from_the_terrace_to_the_hearth():
    end = walk([(0.0, 5.0), (1.6, 3.0), (1.6, 0.3), (1.3, -0.3)], 0.0)
    assert end == pytest.approx(0.0, abs=0.05)


def test_windows_and_walls_block():
    with pytest.raises(AssertionError, match="blocked"):
        walk([(-4.0, 4.0), (-4.0, 0.0)], 0.0)
