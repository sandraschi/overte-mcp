"""Put the hillside house (models/hillside-house) into the running domain, or take it out.

    uv run python scripts/hillside_house.py spawn  [--at X Y Z]
    uv run python scripts/hillside_house.py remove [--at X Y Z]

--at is where the living-room floor goes (default 0 50 -300). Needs the overte-mcp backend and
a connected bridge. `remove` only deletes entities within 120 m whose name starts "House: ".
"""

import argparse
import os
import sys

import httpx

API = os.environ.get("OVERTE_MCP_API", "http://127.0.0.1:11110")
PREFIX = "House: "


def call(path: str, body: dict) -> dict:
    r = httpx.post(API + path, json=body, timeout=180)
    if r.status_code != 200:
        sys.exit(f"{path} failed ({r.status_code}): {r.text}")
    return r.json()


def existing(at: list[float]) -> list[dict]:
    found = call(
        "/api/overte/nearby", {"position": at, "radius": 120, "name_contains": PREFIX.strip()}
    )
    return [e for e in found["items"] if str(e.get("name", "")).startswith(PREFIX)]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("action", choices=("spawn", "remove"))
    ap.add_argument("--at", nargs=3, type=float, default=[0.0, 50.0, -300.0], metavar="N")
    a = ap.parse_args()
    x, y, z = a.at
    here = existing(a.at)
    if a.action == "spawn":
        if here:
            sys.exit(f"{len(here)} house entities are already here; run remove first.")
        res = call(
            "/api/overte/scene/import",
            {"url": f"{API}/models/hillside-house/scene.json", "offset": a.at},
        )
        print(f"Spawned {res['count']} entities.")
        print(f"Arrive on the terrace: hifi://localhost/{x:g},{y + 1.2:g},{z + 5:g}")
        return
    for e in here:
        call("/api/overte/delete", {"entity_id": e["id"]})
    left = existing(a.at)
    print(f"Removed {len(here) - len(left)} of {len(here)} house entities.")
    if left:
        sys.exit("Still there: " + ", ".join(e["name"] for e in left))


if __name__ == "__main__":
    main()
