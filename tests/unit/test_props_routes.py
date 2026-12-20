"""Prop REST routes: list, spawn placement/rotation, script URLs, rollback. The bridge is a test
double; scripts/headless_e2e.py covers the live path."""

import threading

import pytest
from fastapi.testclient import TestClient

from overte_mcp import props_routes
from overte_mcp.bridge_hub import hub
from overte_mcp.http_server import _rotate_vector, app
from overte_mcp.props import PropPart, load_catalogue

WS = f"/api/overte/ws?token={hub.token}"
SQ = 0.7071067811865476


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


def _prop(pid):
    props, _ = load_catalogue()
    return next(p for p in props if p.id == pid)


def _spawn_all(client, ws, body, n):
    t, out = _in_thread(lambda: client.post("/api/overte/props/spawn", json=body))
    cmds = [_answer(ws, entity_id=f"{{e{i}}}") for i in range(n)]
    t.join(10)
    return out["r"], cmds


def test_props_list_needs_no_bridge(client):
    r = client.get("/api/overte/props")
    assert r.status_code == 200
    body = r.json()
    assert len(body["props"]) >= 25
    assert body["errors"] == []
    assert "furniture" in body["categories"]


def test_prop_spawn_places_and_rotates_parts(client):
    prop = _prop("bench")
    with client.websocket_connect(WS) as ws:
        ws.send_json({"type": "hello", "mode": "agent", "can_rez": True})
        _wait_modes(client, {"agent"})
        r, cmds = _spawn_all(
            client, ws, {"prop": "bench", "position": [10, 0, 5], "yaw": 90}, len(prop.parts)
        )
    assert r.status_code == 200, r.text
    assert len(r.json()["entity_ids"]) == len(prop.parts)
    yaw_q = (0.0, SQ, 0.0, SQ)
    for part, cmd in zip(prop.parts, cmds, strict=True):
        assert cmd["action"] == "spawn"
        p = cmd["properties"]
        ox, oy, oz = _rotate_vector(yaw_q, tuple(part.offset))
        assert p["position"]["x"] == pytest.approx(10 + ox)
        assert p["position"]["y"] == pytest.approx(oy)
        assert p["position"]["z"] == pytest.approx(5 + oz)
        exp = props_routes.part_rotation(90, part)
        rot = (p["rotation"]["x"], p["rotation"]["y"], p["rotation"]["z"], p["rotation"]["w"])
        assert rot == pytest.approx(exp)
    assert cmds[0]["properties"]["name"] == "Bench #0"


def test_part_rotation_pitch_90():
    q = props_routes.part_rotation(0.0, PropPart(type="Box", dimensions=[1, 1, 1], pitch=90.0))
    assert q == pytest.approx((SQ, 0.0, 0.0, SQ))
    # yaw 90 then pitch 90: q_yaw * q_pitch
    q = props_routes.part_rotation(90.0, PropPart(type="Box", dimensions=[1, 1, 1], pitch=90.0))
    assert q == pytest.approx((0.5, 0.5, -0.5, 0.5))


def test_spinning_pedestal_uses_angular_velocity_and_serves_scripts(client):
    prop = _prop("spinning-pedestal")
    with client.websocket_connect(WS) as ws:
        ws.send_json({"type": "hello", "mode": "agent", "can_rez": True})
        _wait_modes(client, {"agent"})
        r, cmds = _spawn_all(
            client, ws, {"prop": "spinning-pedestal", "position": [0, 0, 0]}, len(prop.parts)
        )
    assert r.status_code == 200, r.text
    assert not [c for c in cmds if c["properties"].get("script")]
    spinner = [c for c in cmds if "angularVelocity" in c["properties"]]
    assert len(spinner) == 1
    assert spinner[0]["properties"]["angularVelocity"] == {"x": 0, "y": 0.785, "z": 0}
    assert spinner[0]["properties"]["angularDamping"] == 0
    raw = client.get("/api/overte/scripts/spin.js/raw")
    assert raw.status_code == 200
    assert "javascript" in raw.headers["content-type"]
    assert raw.text.strip()
    assert client.get("/api/overte/scripts/nope.js/raw").status_code == 404


def test_prop_spawn_server_script_url(client):
    with client.websocket_connect(WS) as ws:
        ws.send_json({"type": "hello", "mode": "agent", "can_rez": True})
        _wait_modes(client, {"agent"})
        r, cmds = _spawn_all(client, ws, {"prop": "heartbeat-cube", "position": [0, 0, 0]}, 1)
    assert r.status_code == 200, r.text
    assert cmds[0]["properties"]["serverScripts"].endswith(
        "/api/overte/scripts/server-heartbeat.js/raw"
    )


def test_prop_spawn_rolls_back_on_part_failure(client):
    assert len(_prop("bench").parts) >= 2
    with client.websocket_connect(WS) as ws:
        ws.send_json({"type": "hello", "mode": "agent", "can_rez": True})
        _wait_modes(client, {"agent"})
        t, out = _in_thread(
            lambda: client.post(
                "/api/overte/props/spawn", json={"prop": "bench", "position": [0, 0, 0]}
            )
        )
        _answer(ws, entity_id="{a}")
        cmd = ws.receive_json()
        ws.send_json({"request_id": cmd["request_id"], "status": "error", "message": "boom"})
        undo = _answer(ws)
        t.join(10)
    assert undo["action"] == "delete"
    assert undo["entity_id"] == "{a}"
    r = out["r"]
    assert r.status_code == 400
    assert "part 1" in r.json()["detail"] and "boom" in r.json()["detail"]


def test_prop_spawn_headless_needs_position(client):
    with client.websocket_connect(WS) as ws:
        ws.send_json({"type": "hello", "mode": "agent", "can_rez": True})
        _wait_modes(client, {"agent"})
        r = client.post("/api/overte/props/spawn", json={"prop": "bench"})
    assert r.status_code == 400
    assert "position_required" in r.json()["detail"]


def test_prop_spawn_unknown_prop(client):
    body = {"prop": "nope", "position": [0, 0, 0]}
    assert client.post("/api/overte/props/spawn", json=body).status_code == 503
    with client.websocket_connect(WS) as ws:
        ws.send_json({"type": "hello", "mode": "agent", "can_rez": True})
        _wait_modes(client, {"agent"})
        r = client.post("/api/overte/props/spawn", json=body)
    assert r.status_code == 400
    assert "bench" in r.json()["detail"]


def test_prop_spawn_not_permanent_sets_lifetime(client):
    n = len(_prop("bench").parts)
    with client.websocket_connect(WS) as ws:
        ws.send_json({"type": "hello", "mode": "agent", "can_rez": True})
        _wait_modes(client, {"agent"})
        r, cmds = _spawn_all(
            client, ws, {"prop": "bench", "position": [0, 0, 0], "permanent": False}, n
        )
    assert r.status_code == 200, r.text
    assert all(c["properties"]["lifetime"] == 3600 for c in cmds)


def test_prop_spawn_color_only_when_recolorable(client):
    n = len(_prop("bench").parts)
    with client.websocket_connect(WS) as ws:
        ws.send_json({"type": "hello", "mode": "agent", "can_rez": True})
        _wait_modes(client, {"agent"})
        r, cmds = _spawn_all(
            client, ws, {"prop": "bench", "position": [0, 0, 0], "color": [1, 0, 0]}, n
        )
    assert r.status_code == 200, r.text
    assert cmds[0]["properties"]["color"] == {"red": 255, "green": 0, "blue": 0}


def test_prop_spawn_non_recolorable_keeps_part_color(client):
    prop = _prop("mirror")
    assert not prop.recolorable
    with client.websocket_connect(WS) as ws:
        ws.send_json({"type": "hello", "mode": "agent", "can_rez": True})
        _wait_modes(client, {"agent"})
        r, cmds = _spawn_all(
            client, ws, {"prop": "mirror", "position": [0, 0, 0], "color": [1, 0, 0]}, 1
        )
    assert r.status_code == 200, r.text
    assert cmds[0]["properties"]["color"] != {"red": 255, "green": 0, "blue": 0}
    assert cmds[0]["properties"]["color"]["red"] == round(prop.parts[0].color[0] * 255)


def test_prop_spawn_color_out_of_range(client):
    with client.websocket_connect(WS) as ws:
        ws.send_json({"type": "hello", "mode": "agent", "can_rez": True})
        _wait_modes(client, {"agent"})
        r = client.post(
            "/api/overte/props/spawn",
            json={"prop": "bench", "position": [0, 0, 0], "color": [2, 0, 0]},
        )
    assert r.status_code == 400


def test_prop_spawn_rollback_lists_orphans_when_undo_fails(client):
    with client.websocket_connect(WS) as ws:
        ws.send_json({"type": "hello", "mode": "agent", "can_rez": True})
        _wait_modes(client, {"agent"})
        t, out = _in_thread(
            lambda: client.post(
                "/api/overte/props/spawn", json={"prop": "bench", "position": [0, 0, 0]}
            )
        )
        _answer(ws, entity_id="{a}")
        cmd = ws.receive_json()
        ws.send_json({"request_id": cmd["request_id"], "status": "error", "message": "boom"})
        cmd = ws.receive_json()
        ws.send_json({"request_id": cmd["request_id"], "status": "error", "message": "nope"})
        t.join(10)
    detail = out["r"].json()["detail"]
    assert out["r"].status_code == 400
    assert "orphaned" in detail and "{a}" in detail and "Rolled back" not in detail


@pytest.mark.parametrize("path", ["/raw", ""])
@pytest.mark.parametrize(
    "name", ["..%5C..%5Csecret.js", "..%2Fsecret.js", "..", "a%5Cb.js", "x.txt"]
)
def test_script_routes_reject_traversal(client, path, name):
    r = client.get(f"/api/overte/scripts/{name}{path}")
    assert r.status_code in (400, 404)
    assert client.get(f"/api/overte/scripts/spin.js{path}").status_code == 200


@pytest.mark.parametrize(
    "raw",
    [
        '{"prop": "bench", "position": [0, NaN, 0]}',
        '{"prop": "bench", "position": [Infinity, 0, 0]}',
        '{"prop": "bench", "position": [0, 0, 0], "yaw": NaN}',
        '{"prop": "bench", "position": [0, 0, 0], "color": [-Infinity, 0, 0]}',
    ],
)
def test_prop_spawn_rejects_non_finite_numbers(client, raw):
    r = client.post(
        "/api/overte/props/spawn", content=raw, headers={"content-type": "application/json"}
    )
    assert r.status_code == 422, r.text


def test_prop_spawn_rolls_back_when_send_raises(client, monkeypatch):
    """The bridge drops mid-spawn: _send_ws_command raises on the second part."""
    from overte_mcp import http_server

    calls: list[tuple[str, dict]] = []

    async def fake_send(action, payload):
        calls.append((action, payload))
        if action == "delete":
            return {"status": "success"}
        if sum(1 for a, _ in calls if a == "spawn") == 2:
            raise ConnectionError("bridge went away")
        return {"status": "success", "entity_id": "{first}"}

    monkeypatch.setattr(http_server, "_send_ws_command", fake_send)
    monkeypatch.setattr(http_server, "_require_bridge", lambda: None)
    r = client.post("/api/overte/props/spawn", json={"prop": "bench", "position": [0, 0, 0]})
    assert r.status_code == 400, r.text
    detail = r.json()["detail"]
    assert "part 1" in detail and "bridge went away" in detail
    assert "Rolled back 1" in detail
    assert [a for a, _ in calls] == ["spawn", "spawn", "delete"]
    assert calls[2][1] == {"entity_id": "{first}"}
    assert "{first}" not in http_server._tracked_entities
