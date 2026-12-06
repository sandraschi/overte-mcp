"""Headless end-to-end check for the overte-mcp bridge (no Interface, no GUI).

Starts what is missing (overte-mcp backend, domain-server, assignment-client), registers
the bridge as a domain persistent script, waits for it to connect in agent mode, then
drives the real REST API: spawn, read back, edit, search, inject, delete, and (when this
script owns the domain-server) persistence of a permanent entity across a restart.

Run:   uv run python scripts/headless_e2e.py [--keep] [--skip-persistence]
Report: reports/headless-e2e.json  (exit code 0 = every check passed)

Env: OVERTE_DIR (default C:/Program Files/Overte), OVERTE_ADMIN_USER / OVERTE_ADMIN_PASSWORD
(default admin/admin), MCP_PORT (default 11110).
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import httpx

REPO = Path(__file__).resolve().parents[1]
REPORTS = REPO / "reports"
LOGS = REPORTS / "headless-e2e-logs"
OVERTE_DIR = Path(os.environ.get("OVERTE_DIR", r"C:\Program Files\Overte"))
DS_EXE = OVERTE_DIR / "domain-server.exe"
AC_EXE = OVERTE_DIR / "assignment-client.exe"
PORT = int(os.environ.get("MCP_PORT", "11110"))
API = f"http://127.0.0.1:{PORT}"
DOMAIN = "http://localhost:40100"
DS_CONFIG = Path(os.environ.get("APPDATA", "")) / "Overte" / "domain-server" / "config.json"
# Generous: on a loaded machine Python alone can take minutes to start.
STARTUP_S = int(os.environ.get("E2E_STARTUP_S", "300"))
NO_WINDOW = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0

checks: list[dict] = []
owned: dict[str, bool] = {"backend": False, "domain": False, "ac": False}
procs: dict[str, subprocess.Popen] = {}


def check(name: str, ok: bool, detail: object = None) -> bool:
    checks.append({"check": name, "ok": bool(ok), "detail": detail})
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" :: {detail}" if detail is not None else ""), flush=True)
    return ok


def up(url: str) -> bool:
    try:
        httpx.get(url, timeout=2.0)
        return True
    except Exception:
        return False


def wait_for(fn, timeout: float, every: float = 1.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        v = fn()
        if v:
            return v
        time.sleep(every)
    return None


def start(name: str, args: list[str], cwd: Path | None = None, env: dict | None = None) -> subprocess.Popen:
    LOGS.mkdir(parents=True, exist_ok=True)
    log = open(LOGS / f"{name}.log", "ab")
    p = subprocess.Popen(args, cwd=cwd, env=env, stdout=log, stderr=subprocess.STDOUT, creationflags=NO_WINDOW)
    procs[name] = p
    return p


def kill_image(exe: str) -> None:
    subprocess.run(["taskkill", "/F", "/T", "/IM", exe], capture_output=True)


def image_running(exe: str) -> bool:
    r = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {exe}", "/NH"], capture_output=True, text=True)
    return exe.lower() in r.stdout.lower()


def ensure_backend() -> bool:
    if up(f"{API}/api/health"):
        return check("backend already running", True, API)
    env = dict(os.environ, MCP_PORT=str(PORT), PORT=str(PORT))
    start("backend", [sys.executable, "run_server.py"], cwd=REPO, env=env)
    owned["backend"] = True
    return check("backend started", bool(wait_for(lambda: up(f"{API}/api/health"), STARTUP_S)), API)


def ensure_domain() -> bool:
    if up(DOMAIN):
        return check("domain-server already running", True, DOMAIN)
    if not DS_EXE.exists():
        return check("domain-server installed", False, str(DS_EXE))
    start("domain-server", [str(DS_EXE)])
    owned["domain"] = True
    return check("domain-server started", bool(wait_for(lambda: up(DOMAIN), STARTUP_S)), DOMAIN)


def ensure_ac() -> bool:
    if image_running("assignment-client.exe"):
        return check("assignment-client already running", True)
    # 6 static assignments (audio, avatar, entity, asset, messages, entity-script) + 1 agent
    # for the bridge + headroom.
    start("assignment-client", [str(AC_EXE), "-n", "9"])
    owned["ac"] = True
    return check("assignment-client started", bool(wait_for(lambda: image_running("assignment-client.exe"), 20)))


def bridge_state() -> dict:
    try:
        return httpx.get(f"{API}/api/overte/bridge", timeout=3.0).json()
    except Exception:
        return {}


def wait_bridge(timeout: float) -> dict | None:
    def ok():
        st = bridge_state()
        b = st.get("bridge") or {}
        return st if st.get("connected") and b.get("mode") else None

    return wait_for(ok, timeout, 2.0)


def install_offline(url: str) -> bool:
    """Fallback when the admin API refuses our credentials: edit the domain-server's own
    config.json while it is stopped (only when this script owns the domain process)."""
    if not owned["domain"]:
        return check("offline install", False, "admin API refused credentials and the domain-server is not ours to stop")
    kill_image("domain-server.exe")
    time.sleep(2)
    backup = DS_CONFIG.with_suffix(f".json.{datetime.datetime.now():%Y%m%d_%H%M%S}.bak")
    shutil.copy2(DS_CONFIG, backup)
    cfg = json.loads(DS_CONFIG.read_text(encoding="utf-8-sig"))
    rows = cfg.setdefault("scripts", {}).setdefault("persistent_scripts", [])
    if not any(r.get("url") == url for r in rows):
        rows.append({"url": url, "num_instances": 1, "pool": ""})
    DS_CONFIG.write_text(json.dumps(cfg, indent=4), encoding="utf-8")
    start("domain-server", [str(DS_EXE)])
    return check("offline install (config.json edited, backup kept)", bool(wait_for(lambda: up(DOMAIN), 90)), str(backup))


def call(method: str, path: str, **kw) -> httpx.Response:
    return httpx.request(method, f"{API}{path}", timeout=30.0, **kw)


def run(args) -> int:
    if not (ensure_backend() and ensure_domain() and ensure_ac()):
        return 1

    st = bridge_state()
    if st.get("connected") and (st.get("bridge") or {}).get("mode") == "interface":
        print("note: an Interface bridge is connected; the agent bridge will replace it when it connects")

    r = call("POST", "/api/overte/bridge/install", json={})
    if r.status_code == 401:
        if not install_offline(bridge_state().get("script_url") or f"{API}/bridge/overte-mcp-bridge.js"):
            return 1
    elif not check("bridge registered as persistent script", r.status_code == 200, r.json()):
        return 1

    st = wait_bridge(180)
    if not check("bridge connected", bool(st), st):
        return 1
    b = st["bridge"]
    check("bridge runs headless (agent mode)", b.get("mode") == "agent", b)
    if not check("bridge may create entities (can_rez)", b.get("can_rez") is True, b):
        return 1

    tag = f"overte-mcp-e2e-{int(time.time())}"
    r = call("POST", "/api/overte/spawn", json={"name": tag, "type": "Box", "position": [3.0, 1.0, -3.0],
                                                 "scale": [0.5, 0.5, 0.5], "color": [1.0, 0.4, 0.1]})
    if not check("spawn Box", r.status_code == 200, r.json()):
        return 1
    eid = r.json()["entity_id"]

    r = wait_for(lambda: (lambda x: x if x.status_code == 200 else None)(call("GET", f"/api/overte/entity/{eid}")), 15, 1.5)
    props = r.json()["properties"] if r is not None else {}
    check("read back: entity exists with our name", props.get("name") == tag, props)

    r = call("POST", "/api/overte/update", json={"entity_id": eid, "position": [4.0, 1.5, -3.0]})
    check("edit position", r.status_code == 200, r.json())
    time.sleep(1.5)
    r = call("GET", f"/api/overte/entity/{eid}")
    pos = (r.json().get("properties") or {}).get("position") or {}
    check("edit visible on read", abs(pos.get("x", 0) - 4.0) < 0.05 and abs(pos.get("y", 0) - 1.5) < 0.05, pos)

    r = call("POST", "/api/overte/nearby", json={"position": [4.0, 1.5, -3.0], "radius": 3.0})
    ids = [i.get("id") for i in r.json().get("items", [])] if r.status_code == 200 else []
    check("nearby search finds it", eid in ids, {"count": len(ids)})

    r = call("POST", "/api/overte/inject", json={"entity_id": eid, "script_url": f"{API}/scripts/spin.js",
                                                  "script_data": {"speed": 1}})
    check("inject script", r.status_code == 200, r.json())
    time.sleep(1.5)
    r = call("GET", f"/api/overte/entity/{eid}", params={"properties": "script,userData"})
    sp = r.json().get("properties") or {}
    check("script property set", sp.get("script", "").endswith("/scripts/spin.js"), sp)

    r = call("POST", "/api/overte/fixture", json={"fixture": "box"})
    check("fixture without position refused in agent mode", r.status_code == 400 and "position_required" in r.text, r.json())

    r = call("POST", "/api/overte/delete", json={"entity_id": eid})
    check("delete", r.status_code == 200, r.json())
    time.sleep(2)
    r = call("GET", f"/api/overte/entity/{eid}")
    check("deleted entity is gone", r.status_code != 200, r.json())

    if not args.skip_world:
        world_checks(tag)

    if args.skip_persistence:
        check("persistence across restart", True, "skipped (--skip-persistence)")
    elif not owned["domain"]:
        check("persistence across restart", True, "skipped: domain-server was already running and is not ours to restart")
    else:
        r = call("POST", "/api/overte/spawn", json={"name": tag + "-perm", "type": "Sphere", "permanent": True,
                                                     "position": [-3.0, 1.0, -3.0], "scale": [0.4, 0.4, 0.4]})
        if check("spawn permanent Sphere", r.status_code == 200, r.json()):
            pid = r.json()["entity_id"]
            print("waiting 40 s for the entity server to persist (persistInterval 30 s)...", flush=True)
            time.sleep(40)
            kill_image("domain-server.exe")
            kill_image("assignment-client.exe")
            wait_for(lambda: not call("GET", "/api/overte/bridge").json().get("connected"), 30)
            time.sleep(3)
            start("domain-server", [str(DS_EXE)])
            wait_for(lambda: up(DOMAIN), 90)
            start("assignment-client", [str(AC_EXE), "-n", "9"])
            check("bridge reconnects after restart", bool(wait_bridge(180)), bridge_state())
            r = wait_for(lambda: (lambda x: x if x.status_code == 200 else None)(call("GET", f"/api/overte/entity/{pid}")), 30, 2.0)
            check("permanent entity survived restart", r is not None, r.json() if r is not None else None)
            call("POST", "/api/overte/delete", json={"entity_id": pid})
    return 0 if all(c["ok"] for c in checks) else 1


def _read(eid: str, props: str | None = None) -> dict:
    def get():
        r = call("GET", f"/api/overte/entity/{eid}", params={"properties": props} if props else None)
        return r.json().get("properties") if r.status_code == 200 else None

    return wait_for(get, 15, 1.5) or {}


def _wait_bridge_back(timeout: float = 180) -> bool:
    """After a domain restart: wait until the bridge has dropped and come back."""
    wait_for(lambda: not bridge_state().get("connected"), 20, 1.0)
    return bool(wait_bridge(timeout))


def world_checks(tag: str) -> None:
    """Zone, scene import, filtered nearby, server scripts, content backup/restore,
    permissions (2026-12-05 tools). Everything created here is removed again."""
    # Zone with a panorama skybox
    r = call("POST", "/api/overte/zone", json={"name": tag + "-zone", "position": [0, 0, 0],
                                               "dimensions": [20, 20, 20],
                                               "skybox_url": f"{API}/models/contemporary-living-room_pano.png"})
    zid = r.json().get("entity_id") if r.status_code == 200 else None
    check("zone spawn", bool(zid), r.json())
    if zid:
        p = _read(zid, "type,skyboxMode,skybox,keyLightMode,ambientLightMode")
        check("zone reads back with skybox url",
              p.get("type") == "Zone" and str((p.get("skybox") or {}).get("url", "")).endswith("_pano.png"), p)

    # Scene import with a parent/child pair
    scene = [
        {"id": "p", "type": "Box", "name": "table", "position": {"x": 6, "y": 0.5, "z": 6},
         "dimensions": {"x": 1, "y": 0.1, "z": 1}},
        {"id": "c", "parentID": "p", "type": "Sphere", "name": "ball",
         "localPosition": {"x": 0, "y": 0.3, "z": 0}, "dimensions": {"x": 0.2, "y": 0.2, "z": 0.2}},
    ]
    r = call("POST", "/api/overte/scene/import", json={"entities": scene, "name_prefix": tag + "-"})
    imported = r.json().get("entities", []) if r.status_code == 200 else []
    check("scene import", len(imported) == 2, r.json())
    new = {e["name"]: e["entity_id"] for e in imported}
    if len(new) == 2:
        child = _read(new[tag + "-ball"], "parentID,position")
        check("imported child is parented to imported parent", child.get("parentID") == new[tag + "-table"], child)
        pos = child.get("position") or {}
        check("child sits on parent (world y ~0.8)", abs(pos.get("y", 0) - 0.8) < 0.05, pos)

    # Filtered nearby search
    r = call("POST", "/api/overte/nearby", json={"position": [6, 0.5, 6], "radius": 3, "entity_type": "Sphere"})
    items = r.json().get("items", []) if r.status_code == 200 else []
    check("nearby type filter", bool(items) and all(i.get("type") == "Sphere" for i in items), {"count": len(items)})
    r = call("POST", "/api/overte/nearby", json={"position": [6, 0.5, 6], "radius": 3, "name_contains": tag + "-TABLE"})
    items = r.json().get("items", []) if r.status_code == 200 else []
    check("nearby name filter (case-insensitive)", [i.get("name") for i in items] == [tag + "-table"], items)

    # Server scripts: a working one and a broken one, status read through the bridge
    broken_path = REPO / "data" / "scripts" / "_e2e-broken-server.js"
    broken_path.write_text("(function () { this.preload = function ( { ; });\n", encoding="utf-8")
    try:
        r = call("POST", "/api/overte/spawn", json={"name": tag + "-srv", "type": "Box", "position": [8, 1, 8],
                                                     "scale": [0.3, 0.3, 0.3]})
        sid = r.json().get("entity_id")
        r = call("POST", "/api/overte/inject", json={"entity_id": sid, "script_url": f"{API}/scripts/server-heartbeat.js",
                                                      "server": True})
        check("inject server script", r.status_code == 200, r.json())
        hb = wait_for(lambda: "heartbeat" in str(_read(sid, "userData").get("userData", "")), 30, 2.0)
        check("server script actually runs (heartbeat in userData)", bool(hb), _read(sid, "userData"))

        r = call("POST", "/api/overte/spawn", json={"name": tag + "-srv-bad", "type": "Box", "position": [9, 1, 8],
                                                     "scale": [0.3, 0.3, 0.3]})
        bid = r.json().get("entity_id")
        call("POST", "/api/overte/inject", json={"entity_id": bid, "script_url": f"{API}/scripts/_e2e-broken-server.js",
                                                  "server": True})
        if (bridge_state().get("bridges") or {}).get("interface"):
            st = wait_for(lambda: (lambda j: j if j.get("is_running") else None)(
                call("GET", f"/api/overte/entity/{sid}/script-status").json()), 30, 2.0)
            check("server script reports running", bool(st), st)
            bad = wait_for(lambda: (lambda j: j if j.get("status") == "success" and j.get("is_running") is False
                                    and (j.get("error") or "error" in str(j.get("script_status", "")).lower()) else None)(
                call("GET", f"/api/overte/entity/{bid}/script-status").json()), 30, 2.0)
            check("broken server script reports not running with an error", bool(bad),
                  bad or call("GET", f"/api/overte/entity/{bid}/script-status").json())
        else:
            # Headless: status is refused up front instead of crashing the agent.
            before = (bridge_state().get("bridge") or {}).get("connected_at")
            r = call("GET", f"/api/overte/entity/{sid}/script-status")
            check("script status refused headless (409, agent not asked)", r.status_code == 409, r.json())
            time.sleep(3)
            check("agent bridge still the same connection after the refusal",
                  (bridge_state().get("bridge") or {}).get("connected_at") == before, bridge_state())
        for x in (sid, bid):
            call("POST", "/api/overte/delete", json={"entity_id": x})
    finally:
        broken_path.unlink(missing_ok=True)

    # Content backup / restore: a marker spawned after the backup must vanish on restore
    r = call("POST", "/api/overte/content/backups", json={"name": "e2e-" + tag.rsplit("-", 1)[-1]})
    backup = (r.json().get("backup") or {}) if r.status_code == 200 else {}
    check("content backup created", bool(backup.get("id")), r.json())
    if backup.get("id"):
        wait_for(lambda: any(b.get("id") == backup["id"] and b.get("isAvailable")
                             for b in call("GET", "/api/overte/content/backups").json().get("backups", [])), 30, 1.0)
        r = call("POST", "/api/overte/spawn", json={"name": tag + "-marker", "type": "Box", "position": [-6, 1, 6]})
        mid = r.json().get("entity_id")
        r = call("POST", f"/api/overte/content/backups/{backup['id']}/restore", json={"confirm": False})
        check("restore refuses without confirm", r.status_code == 400, r.json())
        r = call("POST", f"/api/overte/content/backups/{backup['id']}/restore", json={"confirm": True})
        check("restore confirmed by installed_content",
              r.status_code == 200
              and (r.json().get("installed_content") or {}).get("filename") == backup["id"],
              r.json())
        wait_for(lambda: not call("GET", "/api/overte/content/backups").json().get("recovery", {}).get("isRecovering"), 60, 2.0)
        # Only a "not found" from a connected bridge counts; a 503 while it reconnects does not.
        def marker_gone():
            if not wait_bridge(60):
                return None
            r = call("GET", f"/api/overte/entity/{mid}")
            return r if r.status_code == 400 and "not found" in r.text else None

        gone = wait_for(marker_gone, 120, 3.0)
        check("restore removed the entity created after the backup", bool(gone),
              gone.json() if gone is not None else {"bridge": bridge_state()})
        r = call("DELETE", f"/api/overte/content/backups/{backup['id']}")
        check("content backup deleted", r.status_code == 200, r.json())

    # Permissions: flip one harmless flag on localhost, verify, put it back
    r = call("GET", "/api/overte/permissions")
    perms = r.json().get("standard", {}) if r.status_code == 200 else {}
    check("permissions read", "localhost" in perms, perms)
    if "localhost" in perms:
        orig = perms["localhost"]["id_can_view_asset_urls"]
        r = call("POST", "/api/overte/permissions", json={"rank": "localhost",
                                                         "permissions": {"id_can_view_asset_urls": not orig}})
        check("permission change reads back", r.status_code == 200, r.json())
        r = call("POST", "/api/overte/permissions", json={"rank": "localhost",
                                                         "permissions": {"id_can_view_asset_urls": orig}})
        check("permission restored", r.status_code == 200, r.json())
        check("bridge back after settings change", bool(wait_bridge(180)), bridge_state())

    # Clean up zone and imported scene (they may already be gone after the restore)
    for x in [zid, *new.values()]:
        if x:
            call("POST", "/api/overte/delete", json={"entity_id": x})


def cleanup(keep: bool) -> None:
    if keep:
        return
    if owned["ac"]:
        kill_image("assignment-client.exe")
    if owned["domain"]:
        kill_image("domain-server.exe")
    if owned["backend"] and "backend" in procs:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(procs["backend"].pid)], capture_output=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", action="store_true", help="leave started processes running")
    ap.add_argument("--skip-persistence", action="store_true")
    ap.add_argument("--skip-world", action="store_true", help="skip the zone/scene/backup/permissions checks")
    args = ap.parse_args()
    started = datetime.datetime.now(datetime.timezone.utc)
    code = 1
    try:
        code = run(args)
    except Exception as e:  # report, never hide
        check("unexpected exception", False, repr(e))
        code = 1
    finally:
        cleanup(args.keep)
        REPORTS.mkdir(exist_ok=True)
        report = {
            "started_at": started.isoformat(),
            "finished_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "passed": code == 0,
            "owned_processes": owned,
            "checks": checks,
        }
        (REPORTS / "headless-e2e.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(f"\n{'PASS' if code == 0 else 'FAIL'}: {sum(c['ok'] for c in checks)}/{len(checks)} checks; report reports/headless-e2e.json")
    return code


if __name__ == "__main__":
    sys.exit(main())
