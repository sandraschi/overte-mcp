"""Live questions that decide how spawned projects will be moved and removed.

    uv run python scripts/project_spikes.py [--at X Y Z]

Needs the overte-mcp backend and a bridge in a real domain. Spawns one invisible parent with two
small boxes 200 m up, moves the parent, deletes it, reads the world after each step, and cleans up.
Every entity also has a 10-minute lifetime. Results go to reports/project-spikes.json.
Exit code: 0 = every question got an answer (whatever it was), 1 = something could not be measured.
"""

import argparse
import json
import os
import sys
import time
import uuid
from pathlib import Path

import httpx

API = os.environ.get("OVERTE_MCP_API", "http://127.0.0.1:11110")
REPORT = Path(__file__).resolve().parents[1] / "reports" / "project-spikes.json"
SETTLE_S = 3.0


def call(path: str, body: dict | None = None) -> dict:
    r = httpx.request("GET" if body is None else "POST", API + path, json=body, timeout=60)
    if r.status_code != 200:
        raise RuntimeError(f"{path} gave {r.status_code}: {r.text[:300]}")
    return r.json()


def positions(at: list[float], tag: str) -> dict[str, list[float]]:
    """World positions of this run's entities, read from the live world, by short name."""
    found = call("/api/overte/nearby", {"position": at, "radius": 60, "name_contains": tag})
    out = {}
    for e in found["items"]:
        p = e["position"]
        xyz = [p["x"], p["y"], p["z"]] if isinstance(p, dict) else p
        out[str(e["name"]).removeprefix(tag + " ")] = [round(v, 3) for v in xyz]
    return out


def near(a: list[float], b: list[float]) -> bool:
    return max(abs(x - y) for x, y in zip(a, b, strict=True)) < 0.02


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--at", nargs=3, type=float, default=[0.0, 200.0, 0.0], metavar="N")
    at = ap.parse_args().at
    x, y, z = at
    tag = f"xr-spike-{uuid.uuid4().hex[:6]}"
    boxes = {"a": [1.0, 0.0, 0.0], "b": [0.0, 1.0, 2.0]}
    common = {"type": "Box", "lifetime": 600}
    entities = [
        {**common, "id": "p", "name": f"{tag} parent", "visible": False, "collisionless": True,
         "position": {"x": x, "y": y, "z": z}, "dimensions": {"x": 1, "y": 1, "z": 1}},
        *({**common, "id": k, "name": f"{tag} {k}", "parentID": "p",
           "localPosition": dict(zip("xyz", v, strict=True)),
           "dimensions": {"x": 0.2, "y": 0.2, "z": 0.2}} for k, v in boxes.items()),
    ]  # fmt: skip
    report: dict = {"answers": {}, "observed": {}}
    ids: list[str] = []
    ok = True
    try:
        report["bridge"] = call("/api/overte/bridge").get("bridge")
        res = call("/api/overte/scene/import", {"entities": entities})
        ids = [e["entity_id"] for e in res["entities"]]
        time.sleep(SETTLE_S)

        spawned = positions(at, tag)
        report["observed"]["spawned"] = spawned
        want = {k: [x + v[0], y + v[1], z + v[2]] for k, v in boxes.items()}
        if set(spawned) != {"parent", "a", "b"}:
            raise RuntimeError(f"not all three entities can be read back: {spawned}")
        report["answers"]["children_spawn_at_local_offset"] = all(near(spawned[k], want[k]) for k in want)

        call("/api/overte/update", {"entity_id": ids[0], "position": [x + 10, y, z]})
        time.sleep(SETTLE_S)
        moved = positions(at, tag)
        report["observed"]["after_moving_parent"] = moved
        if "parent" not in moved or not near(moved["parent"], [x + 10, y, z]):
            raise RuntimeError(f"the parent itself did not move: {moved}")
        report["answers"]["moving_parent_moves_children"] = all(
            k in moved and near(moved[k], [want[k][0] + 10, *want[k][1:]]) for k in want
        )

        start = time.monotonic()
        call(f"/api/overte/entity/{ids[1]}?properties=all")
        report["answers"]["seconds_to_read_one_entity"] = round(time.monotonic() - start, 2)

        call("/api/overte/delete", {"entity_id": ids[0]})
        time.sleep(SETTLE_S)
        left = positions(at, tag)
        report["observed"]["after_deleting_parent"] = left
        if "parent" in left:
            raise RuntimeError("the parent is still there after deleting it")
        report["answers"]["deleting_parent_deletes_children"] = not left
    except (RuntimeError, httpx.HTTPError, KeyError) as e:
        report["error"] = f"{type(e).__name__}: {e}"
        ok = False
    finally:
        for i in reversed(ids):  # children first; the parent may be gone already
            try:
                call("/api/overte/delete", {"entity_id": i})
            except (RuntimeError, httpx.HTTPError):
                pass
        if ids:
            time.sleep(1.5)
            try:
                report["left_behind"] = positions(at, tag)
            except (RuntimeError, httpx.HTTPError) as e:
                report["left_behind"] = f"unknown: {e}"
    REPORT.parent.mkdir(exist_ok=True)
    REPORT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
