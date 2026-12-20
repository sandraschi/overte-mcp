"""Headless bridge: script route, honest no-bridge errors, install, and the WS round trip.

The WebSocket client below is a test double standing in for overte-mcp-bridge.js; the
real bridge is exercised against a live domain by scripts/headless_e2e.py.
"""

import threading
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

from overte_mcp import http_server
from overte_mcp.bridge_hub import hub
from overte_mcp.http_server import app

WS = f"/api/overte/ws?token={hub.token}"


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


def test_bridge_script_ws_url_points_back_at_server(client):
    r = client.get("/bridge/overte-mcp-bridge.js", headers={"host": "goliath:11110"})
    assert r.status_code == 200
    assert f"ws://goliath:11110/api/overte/ws?token={hub.token}" in r.text
    assert "ws://localhost:11110/api/overte/ws" not in r.text
    assert "BRIDGE_VERSION" in r.text


def test_bridge_status_disconnected(client):
    r = client.get("/api/overte/bridge")
    assert r.status_code == 200
    body = r.json()
    assert body["connected"] is False
    assert body["bridge"] is None
    assert body["script_url"].endswith("/bridge/overte-mcp-bridge.js")


@pytest.mark.parametrize(
    "method,path,json",
    [
        ("post", "/api/overte/spawn", {"name": "x", "type": "Box", "position": [0, 0, 0]}),
        ("post", "/api/overte/inject", {"entity_id": "e", "script_url": "http://s/x.js"}),
        ("post", "/api/overte/delete", {"entity_id": "e"}),
        ("post", "/api/overte/nearby", {"radius": 5}),
        ("get", "/api/overte/avatar", None),
    ],
)
def test_no_bridge_is_503_not_simulated(client, method, path, json):
    r = (
        getattr(client, method)(path, json=json)
        if json is not None
        else getattr(client, method)(path)
    )
    assert r.status_code == 503
    assert "bridge_not_connected" in r.json()["detail"]


class _FakeDomain:
    """Minimal domain-server admin API: persistent scripts live in content settings only.

    `drop_writes` reproduces the real failure found live on 2026-12-04: the domain answers
    {"status": "success"} to a write it does not apply."""

    def __init__(self, rows, drop_writes=False):
        self.rows = list(rows)
        self.drop_writes = drop_writes
        self.posts: list[tuple[str, dict]] = []

    async def get(self, url, *args, **kwargs):
        assert url.endswith("/content-settings.json"), url
        return httpx.Response(
            200,
            json={"values": {"scripts": {"persistent_scripts": self.rows or ""}}},
            request=httpx.Request("GET", url),
        )

    async def post(self, url, *args, json=None, **kwargs):
        assert url.endswith("/content-settings.json"), url
        self.posts.append((url, json))
        if not self.drop_writes:
            self.rows = list(json["scripts"]["persistent_scripts"])
        return httpx.Response(200, json={"status": "success"}, request=httpx.Request("POST", url))


def _patched(domain):
    return (
        patch("httpx.AsyncClient.get", new=AsyncMock(side_effect=domain.get)),
        patch("httpx.AsyncClient.post", new=AsyncMock(side_effect=domain.post)),
    )


def test_install_appends_once_and_is_idempotent(client):
    url = http_server._bridge_script_url()
    domain = _FakeDomain([{"url": "http://example/other.js", "num_instances": 1, "pool": ""}])
    g, p = _patched(domain)
    with g, p:
        r = client.post("/api/overte/bridge/install", json={})
        assert r.status_code == 200, r.text
        assert r.json()["changed"] is True
        assert [row["url"] for row in domain.rows] == ["http://example/other.js", url]

        r2 = client.post("/api/overte/bridge/install", json={})
        assert r2.json()["changed"] is False
        assert len(domain.posts) == 1


def test_install_on_empty_table(client):
    # Overte returns an empty table as "" rather than [].
    domain = _FakeDomain([])
    g, p = _patched(domain)
    with g, p:
        r = client.post("/api/overte/bridge/install", json={})
    assert r.status_code == 200, r.text
    assert [row["url"] for row in domain.rows] == [http_server._bridge_script_url()]


def test_install_fails_when_domain_silently_drops_write(client):
    domain = _FakeDomain([], drop_writes=True)
    g, p = _patched(domain)
    with g, p, patch.object(http_server.asyncio, "sleep", new=AsyncMock()):
        r = client.post("/api/overte/bridge/install", json={})
    assert r.status_code == 502
    assert "reads back" in r.json()["detail"]


def test_install_reports_unreachable_domain(client):
    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as g:
        g.side_effect = httpx.ConnectError("refused")
        r = client.post("/api/overte/bridge/install", json={})
    assert r.status_code == 502
    assert "domain_unreachable" in r.json()["detail"]


def test_ws_round_trip_agent_mode(client):
    with client.websocket_connect(WS) as ws:
        ws.send_json({"type": "hello", "mode": "agent", "version": "2.0.0", "can_rez": True})
        # hello is processed asynchronously; poll status
        for _ in range(50):
            st = client.get("/api/overte/bridge").json()
            if st["connected"] and st["bridge"] and st["bridge"].get("mode") == "agent":
                break
        assert st["bridge"]["mode"] == "agent"

        result = {}

        def do_spawn():
            result["r"] = client.post(
                "/api/overte/spawn",
                json={"name": "Probe", "type": "Box", "position": [1, 0, 2], "permanent": True},
            )

        t = threading.Thread(target=do_spawn)
        t.start()
        cmd = ws.receive_json()
        assert cmd["action"] == "spawn"
        assert cmd["properties"]["position"] == {"x": 1, "y": 0, "z": 2}
        assert cmd["properties"]["lifetime"] == -1
        ws.send_json({"request_id": cmd["request_id"], "status": "success", "entity_id": "{abc}"})
        t.join(timeout=10)
        r = result["r"]
        assert r.status_code == 200, r.text
        assert r.json()["entity_id"] == "{abc}"
        assert r.json()["bridge_mode"] == "agent"

        # fixtures without a position cannot work headless
        r = client.post("/api/overte/fixture", json={"fixture": "box"})
        assert r.status_code == 400
        assert "position_required" in r.json()["detail"]


def test_bridge_status_installed_true(client):
    url = http_server._bridge_script_url()
    domain = _FakeDomain([{"url": url, "num_instances": 1, "pool": ""}])
    g, p = _patched(domain)
    with g, p:
        r = client.get("/api/overte/bridge")
    assert r.status_code == 200, r.text
    assert r.json()["installed"] is True


def test_bridge_status_installed_false(client):
    domain = _FakeDomain([{"url": "http://example/other.js", "num_instances": 1, "pool": ""}])
    g, p = _patched(domain)
    with g, p:
        r = client.get("/api/overte/bridge")
    assert r.status_code == 200, r.text
    assert r.json()["installed"] is False


def test_bridge_status_installed_false_on_empty_table(client):
    domain = _FakeDomain([])
    g, p = _patched(domain)
    with g, p:
        r = client.get("/api/overte/bridge")
    assert r.json()["installed"] is False


@pytest.mark.parametrize(
    "error",
    [
        httpx.ConnectError("refused"),
        httpx.HTTPStatusError(
            "boom",
            request=httpx.Request("GET", "http://d/content-settings.json"),
            response=httpx.Response(500, request=httpx.Request("GET", "http://d/x")),
        ),
    ],
)
def test_bridge_status_installed_null_when_domain_unreachable(client, error):
    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as g:
        g.side_effect = error
        r = client.get("/api/overte/bridge")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["installed"] is None
    assert body["connected"] is False


def test_bridge_status_installed_null_on_401(client):
    async def unauthorized(url, *a, **k):
        return httpx.Response(401, request=httpx.Request("GET", url))

    with patch("httpx.AsyncClient.get", new=AsyncMock(side_effect=unauthorized)):
        r = client.get("/api/overte/bridge")
    assert r.status_code == 200, r.text
    assert r.json()["installed"] is None
