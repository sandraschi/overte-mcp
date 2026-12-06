"""Bridge hub routing and token, plus the 2026-12-05 world routes (zone, scene import,
content backups, permissions, script status). The domain-server and bridges are test
doubles; scripts/headless_e2e.py covers the same paths against a live Overte domain."""

import threading
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from overte_mcp import domain_admin, world_routes
from overte_mcp.bridge_hub import hub
from overte_mcp.http_server import app
from overte_mcp.models import ZoneSpawnInput

WS = f"/api/overte/ws?token={hub.token}"


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


def _wait_modes(client, modes):
    st = {}
    for _ in range(100):
        st = client.get("/api/overte/bridge").json()
        if set(st.get("bridges", {})) == set(modes):
            return st
    raise AssertionError(f"bridges never became {modes}: {st}")


def _answer(ws, **fields):
    cmd = ws.receive_json()
    ws.send_json({"request_id": cmd["request_id"], "status": "success", **fields})
    return cmd


def _in_thread(fn):
    out = {}
    t = threading.Thread(target=lambda: out.setdefault("r", fn()))
    t.start()
    return t, out


# -- hub ------------------------------------------------------------------------------------


def test_ws_without_token_is_refused(client):
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/api/overte/ws") as ws:
            ws.receive_text()
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/api/overte/ws?token=wrong") as ws:
            ws.receive_text()
    assert client.get("/api/overte/bridge").json()["connected"] is False


def test_agent_and_interface_side_by_side(client):
    with client.websocket_connect(WS) as agent, client.websocket_connect(WS) as iface:
        agent.send_json({"type": "hello", "mode": "agent", "can_rez": True})
        iface.send_json({"type": "hello", "mode": "interface", "can_rez": True})
        st = _wait_modes(client, {"agent", "interface"})
        assert st["bridge"]["mode"] == "agent"  # primary

        # World edits go to the agent ...
        t, out = _in_thread(
            lambda: client.post("/api/overte/spawn", json={"name": "A", "position": [0, 0, 0]})
        )
        cmd = _answer(agent, entity_id="{a}")
        t.join(10)
        assert cmd["action"] == "spawn"
        assert out["r"].json()["bridge_mode"] == "agent"

        # ... avatar-relative searches go to Interface.
        t, out = _in_thread(lambda: client.post("/api/overte/nearby", json={"radius": 3}))
        cmd = _answer(iface, items=[])
        t.join(10)
        assert cmd["action"] == "find_nearby"
        assert out["r"].status_code == 200

        # Fixture without position works when an Interface bridge has an avatar.
        t, out = _in_thread(lambda: client.post("/api/overte/fixture", json={"fixture": "ball"}))
        cmd = _answer(
            iface,
            position={"x": 1, "y": 0, "z": 1},
            orientation={"x": 0, "y": 0, "z": 0, "w": 1},
        )
        assert cmd["action"] == "get_avatar"
        cmd = _answer(agent, entity_id="{ball}")
        assert cmd["action"] == "spawn"
        t.join(10)
        assert out["r"].status_code == 200, out["r"].text


def test_newer_bridge_of_same_mode_replaces_older(client):
    with client.websocket_connect(WS) as old:
        old.send_json({"type": "hello", "mode": "agent", "version": "old"})
        _wait_modes(client, {"agent"})
        with client.websocket_connect(WS) as new:
            new.send_json({"type": "hello", "mode": "agent", "version": "new"})
            for _ in range(100):
                st = client.get("/api/overte/bridge").json()
                if st["bridge"] and st["bridge"].get("version") == "new":
                    break
            assert st["bridges"]["agent"]["version"] == "new"


# -- zone -----------------------------------------------------------------------------------


def test_zone_properties_panorama():
    props = world_routes.zone_properties(
        ZoneSpawnInput(position=[1, 2, 3], skybox_url="http://x/pano.png", haze=True)
    )
    assert props["type"] == "Zone"
    assert props["skybox"]["url"] == "http://x/pano.png"
    assert props["skybox"]["color"] == {"red": 255, "green": 255, "blue": 255}
    assert props["ambientLightMode"] == "enabled"
    assert props["ambientLight"]["ambientURL"] == "http://x/pano.png"
    assert props["hazeMode"] == "enabled"
    assert props["position"] == {"x": 1.0, "y": 2.0, "z": 3.0}


def test_zone_properties_flat_color_inherits_ambient():
    props = world_routes.zone_properties(
        ZoneSpawnInput(position=[0, 0, 0], skybox_color=[0, 0, 0.5])
    )
    assert "url" not in props["skybox"]
    assert props["skybox"]["color"] == {"red": 0, "green": 0, "blue": 128}
    assert props["ambientLightMode"] == "inherit"


def test_zone_route_spawns_via_bridge(client):
    with client.websocket_connect(WS) as agent:
        agent.send_json({"type": "hello", "mode": "agent"})
        _wait_modes(client, {"agent"})
        t, out = _in_thread(lambda: client.post("/api/overte/zone", json={"position": [0, 0, 0]}))
        cmd = _answer(agent, entity_id="{zone}")
        t.join(10)
        assert cmd["properties"]["type"] == "Zone"
        assert out["r"].json()["entity_id"] == "{zone}"


# -- scene import ---------------------------------------------------------------------------


def test_plan_import_orders_parents_first_and_offsets():
    ents = [
        {
            "id": "c",
            "parentID": "p",
            "type": "Box",
            "name": "child",
            "localPosition": {"x": 1, "y": 0, "z": 0},
            "position": {"x": 9, "y": 9, "z": 9},
            "created": 1,
        },
        {"id": "p", "type": "Box", "name": "parent", "position": {"x": 0, "y": 0, "z": 0}},
        {
            "type": "Sphere",
            "name": "loose",
            "position": {"x": 5, "y": 0, "z": 0},
            "parentID": "{avatar}",
        },
    ]
    plan = world_routes.plan_import(ents, [10, 0, 0], "imp-")
    order = [p[2]["name"] for p in plan]
    assert order.index("imp-parent") < order.index("imp-child")
    by_name = {p[2]["name"]: p for p in plan}
    parent = by_name["imp-parent"][2]
    assert parent["position"] == {"x": 10, "y": 0, "z": 0}
    old_id, parent_old, child = by_name["imp-child"]
    assert (old_id, parent_old) == ("c", "p")
    assert "position" not in child and "parentID" not in child and "created" not in child
    assert child["localPosition"] == {"x": 1, "y": 0, "z": 0}
    loose = by_name["imp-loose"][2]
    assert loose["parentID"] == "{avatar}"  # outside the set: kept
    assert loose["position"]["x"] == 15


def test_plan_import_rejects_cycles_and_missing_type():
    with pytest.raises(HTTPException):
        world_routes.plan_import(
            [
                {"id": "a", "parentID": "b", "type": "Box"},
                {"id": "b", "parentID": "a", "type": "Box"},
            ],
            [0, 0, 0],
            None,
        )
    with pytest.raises(HTTPException):
        world_routes.plan_import([{"name": "no type"}], [0, 0, 0], None)


def test_scene_import_remaps_parent_ids(client):
    scene = {
        "entities": [
            {
                "id": "c",
                "parentID": "p",
                "type": "Box",
                "name": "child",
                "localPosition": {"x": 1, "y": 0, "z": 0},
            },
            {"id": "p", "type": "Box", "name": "parent", "position": {"x": 0, "y": 0, "z": 0}},
        ]
    }
    with client.websocket_connect(WS) as agent:
        agent.send_json({"type": "hello", "mode": "agent"})
        _wait_modes(client, {"agent"})
        t, out = _in_thread(lambda: client.post("/api/overte/scene/import", json=scene))
        first = _answer(agent, entity_id="{new-parent}")
        second = _answer(agent, entity_id="{new-child}")
        t.join(10)
        assert first["properties"]["name"] == "parent"
        assert second["properties"]["parentID"] == "{new-parent}"
        body = out["r"].json()
        assert body["count"] == 2


# -- content backups / permissions (fake domain-server) ------------------------------------


class _FakeAdmin:
    def __init__(self):
        self.backups = [
            {
                "id": "autobackup-daily-1.zip",
                "name": "daily",
                "isManualBackup": False,
                "createdAtMillis": 1,
            },
        ]
        self.std = [
            {"permissions_id": "localhost", "id_can_connect": False, "id_can_rez": False},
            {"permissions_id": "anonymous", "id_can_connect": False},
        ]
        self.calls = []
        self.drop_writes = False
        self.installed = {"filename": "autobackup-daily-1.zip", "install_time": 100}
        self.drop_recover_reply = False
        self.ignore_recover = False

    async def request(self, method, url, **kw):
        path = url.split(":40100", 1)[-1]
        self.calls.append((method, path))
        req = httpx.Request(method, url)
        if path == "/api/backups" and method == "GET":
            return httpx.Response(
                200,
                json={"backups": self.backups, "status": {}, "installed_content": self.installed},
                request=req,
            )
        if path == "/api/backups" and method == "POST":
            name = kw["data"]["name"]
            self.backups.append(
                {
                    "id": f"backup-{name}-x.zip",
                    "name": name,
                    "isManualBackup": True,
                    "createdAtMillis": 2,
                }
            )
            return httpx.Response(200, json={"success": True}, request=req)
        if path.startswith("/api/backups/recover/"):
            if not self.ignore_recover:
                self.installed = {
                    "filename": path.rsplit("/", 1)[-1],
                    "install_time": self.installed["install_time"] + 1,
                }
            if self.drop_recover_reply:
                raise httpx.RemoteProtocolError("server disconnected", request=req)
            return httpx.Response(200, json={"success": True}, request=req)
        if method == "DELETE" and path.startswith("/api/backups/"):
            return httpx.Response(200, json={"success": True}, request=req)
        if path == "/settings.json" and method == "GET":
            return httpx.Response(
                200, json={"values": {"security": {"standard_permissions": self.std}}}, request=req
            )
        if path == "/settings.json" and method == "POST":
            if not self.drop_writes:
                self.std = kw["json"]["security"]["standard_permissions"]
            return httpx.Response(200, json={"status": "success"}, request=req)
        return httpx.Response(404, text="nope", request=req)


@pytest.fixture()
def fake_admin():
    fake = _FakeAdmin()
    with (
        patch("httpx.AsyncClient.request", new=AsyncMock(side_effect=fake.request)),
        patch.object(domain_admin.asyncio, "sleep", new=AsyncMock()),
    ):
        yield fake


def test_content_backup_create_list_restore_delete(client, fake_admin):
    r = client.post("/api/overte/content/backups", json={"name": "before-edit"})
    assert r.status_code == 200, r.text
    bid = r.json()["backup"]["id"]
    lst = client.get("/api/overte/content/backups").json()
    assert lst["count"] == 2 and lst["backups"][0]["id"] == bid  # newest first

    r = client.post(f"/api/overte/content/backups/{bid}/restore", json={})
    assert r.status_code == 400 and "confirm_required" in r.json()["detail"]
    r = client.post(f"/api/overte/content/backups/{bid}/restore", json={"confirm": True})
    assert r.status_code == 200, r.text
    assert r.json()["installed_content"]["filename"] == bid
    assert ("POST", f"/api/backups/recover/{bid}") in fake_admin.calls

    assert client.delete(f"/api/overte/content/backups/{bid}").status_code == 200
    assert client.post("/api/overte/content/backups", json={"name": "bad name!"}).status_code == 400
    assert client.post(
        "/api/overte/content/backups/..%2Fx/restore", json={"confirm": True}
    ).status_code in (400, 404)


def test_restore_survives_dropped_reply_and_reports_ignored_recover(client, fake_admin):
    bid = client.post("/api/overte/content/backups", json={"name": "x"}).json()["backup"]["id"]
    fake_admin.drop_recover_reply = True
    r = client.post(f"/api/overte/content/backups/{bid}/restore", json={"confirm": True})
    assert r.status_code == 200, r.text
    assert r.json()["installed_content"]["filename"] == bid

    fake_admin.drop_recover_reply = False
    fake_admin.ignore_recover = True
    other = "autobackup-daily-1.zip"
    r = client.post(f"/api/overte/content/backups/{other}/restore", json={"confirm": True})
    assert r.status_code == 502
    assert "did not show as installed" in r.json()["detail"]


def test_permissions_set_reads_back(client, fake_admin):
    r = client.post(
        "/api/overte/permissions",
        json={"rank": "localhost", "permissions": {"id_can_connect": True, "id_can_rez": True}},
    )
    assert r.status_code == 200, r.text
    assert r.json()["before"] == {"id_can_connect": False, "id_can_rez": False}
    got = client.get("/api/overte/permissions").json()["standard"]
    assert got["localhost"]["id_can_connect"] is True
    assert got["anonymous"]["id_can_connect"] is False  # other ranks untouched


def test_permissions_validation_and_dropped_write(client, fake_admin):
    assert (
        client.post(
            "/api/overte/permissions", json={"rank": "admins", "permissions": {}}
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/overte/permissions",
            json={"rank": "localhost", "permissions": {"id_can_fly": True}},
        ).status_code
        == 400
    )
    fake_admin.drop_writes = True
    r = client.post(
        "/api/overte/permissions", json={"rank": "localhost", "permissions": {"id_can_kick": True}}
    )
    assert r.status_code == 502
    assert "did not read back" in r.json()["detail"]


# -- server script status ------------------------------------------------------------------


def test_script_status_goes_to_interface_only(client):
    with client.websocket_connect(WS) as agent, client.websocket_connect(WS) as iface:
        agent.send_json({"type": "hello", "mode": "agent"})
        iface.send_json({"type": "hello", "mode": "interface"})
        _wait_modes(client, {"agent", "interface"})
        t, out = _in_thread(lambda: client.get("/api/overte/entity/{e1}/script-status"))
        cmd = _answer(
            iface, is_running=False, script_status="error_running_script", error_info="boom"
        )
        t.join(10)
        assert cmd["action"] == "server_script_status" and cmd["entity_id"] == "{e1}"
        body = out["r"].json()
        assert body["is_running"] is False and body["error"] == "boom"


def test_script_status_refused_headless_without_asking_agent(client):
    # Asking an agent crashes it (no EntityScriptClient), so the agent must never see this.
    with client.websocket_connect(WS) as agent:
        agent.send_json({"type": "hello", "mode": "agent"})
        _wait_modes(client, {"agent"})
        r = client.get("/api/overte/entity/{e1}/script-status")
        assert r.status_code == 409
        assert "needs_interface_bridge" in r.json()["detail"]
        r = client.get("/api/overte/avatar")
        assert r.status_code == 409 and "no_avatar" in r.json()["detail"]
        # The agent received nothing: the next command it sees is this delete.
        t, out = _in_thread(lambda: client.post("/api/overte/delete", json={"entity_id": "{x}"}))
        assert _answer(agent)["action"] == "delete"
        t.join(10)


def test_world_routes_need_bridge(client):
    assert client.post("/api/overte/zone", json={"position": [0, 0, 0]}).status_code == 503
    assert (
        client.post("/api/overte/scene/import", json={"entities": [{"type": "Box"}]}).status_code
        == 503
    )
    assert client.get("/api/overte/entity/{x}/script-status").status_code == 503
