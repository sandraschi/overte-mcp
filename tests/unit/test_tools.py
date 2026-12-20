"""Unit tests for Overte MCP tools."""

from unittest.mock import AsyncMock, patch

import httpx
import pytest

from overte_mcp.models import DomainStatusInput, EntitySpawnInput, ScriptInjectInput
from overte_mcp.tools.domain import get_domain_status_impl
from overte_mcp.tools.entities import spawn_entity_impl
from overte_mcp.tools.scripting import inject_script_impl


@pytest.mark.asyncio
async def test_domain_status_error_when_offline():
    """No domain-server: an honest error, never placeholder nodes."""
    result = await get_domain_status_impl(DomainStatusInput(host="localhost", port=9999))
    assert result["status"] == "error"
    assert result["source"] == "unreachable"
    assert "domain_unreachable" in result["message"]
    assert "domain" not in result


@pytest.mark.asyncio
async def test_domain_status_live_success():
    """Test get_domain_status_impl successfully handles a live nodes.json response."""
    nodes_response = httpx.Response(
        status_code=200,
        json={"nodes": [{"type": "avatar-mixer", "uuid": "abc-123", "public": {"ip": "goliath"}}]},
    )
    settings_response = httpx.Response(status_code=200, json={"physics": "Bullet"})

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.side_effect = [nodes_response, settings_response]

        result = await get_domain_status_impl(
            DomainStatusInput(host="goliath", port=40100, username="admin", password="admin")
        )
        assert result["status"] == "success"
        assert result["source"] == "live"
        assert len(result["domain"]["nodes"]) == 1
        assert result["domain"]["settings"]["physics"] == "Bullet"


@pytest.mark.asyncio
async def test_domain_status_unauthorized():
    """Test get_domain_status_impl surfaces a clear error on 401, not a silent fallback."""
    unauthorized_response = httpx.Response(status_code=401, json={})

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = unauthorized_response

        result = await get_domain_status_impl(DomainStatusInput(host="goliath", port=40100))
        assert result["status"] == "error"
        assert "401" in result["message"]


@pytest.mark.asyncio
async def test_entity_spawn_errors_without_backend():
    """No backend/bridge: spawn must fail, not invent an entity."""
    input_data = EntitySpawnInput(name="Test Box", type="Box", position=[0, 0, 0], scale=[1, 1, 1])
    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.side_effect = httpx.ConnectError("refused")
        result = await spawn_entity_impl(input_data)
    assert result["status"] == "error"
    assert "entity" not in result
    assert "unreachable" in result["message"]


@pytest.mark.asyncio
async def test_entity_spawn_forwards_all_fields():
    """parent_id/color/light fields used to be dropped on the way to the backend."""
    input_data = EntitySpawnInput(
        name="Lamp",
        type="Light",
        position=[1, 2, 3],
        color=[1, 0.5, 0],
        intensity=2.0,
        parent_id="p-1",
    )
    ok = httpx.Response(200, json={"status": "success", "source": "live", "entity_id": "e-1"})
    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = ok
        result = await spawn_entity_impl(input_data)
        sent = mock_post.call_args.kwargs["json"]
    assert result["entity_id"] == "e-1"
    assert sent["parent_id"] == "p-1"
    assert sent["intensity"] == 2.0
    assert sent["color"] == [1, 0.5, 0]


@pytest.mark.asyncio
async def test_script_inject_errors_without_bridge():
    """Backend up but no bridge: the 503 detail is passed through as an error."""
    input_data = ScriptInjectInput(
        entity_id="test-uuid", script_url="http://scripts/spin.js", script_data={"speed": 5.0}
    )
    resp = httpx.Response(
        503, json={"detail": "bridge_not_connected: no Overte bridge is connected."}
    )
    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = resp
        result = await inject_script_impl(input_data)
    assert result["status"] == "error"
    assert "bridge_not_connected" in result["message"]


@pytest.mark.asyncio
async def test_prop_spawn_forwards_all_fields():
    from overte_mcp.tools.props import spawn_prop_impl

    body = {
        "prop": "bench",
        "position": [1.0, 2.0, 3.0],
        "yaw": 90.0,
        "name": "Bench",
        "color": [0.2, 0.4, 0.6],
        "permanent": False,
    }
    ok = httpx.Response(200, json={"status": "success", "entity_ids": ["a"]})
    with patch("httpx.AsyncClient.request", new_callable=AsyncMock) as mock_req:
        mock_req.return_value = ok
        result = await spawn_prop_impl(body)
    assert result["entity_ids"] == ["a"]
    args = mock_req.call_args
    assert args.args[0] == "POST"
    assert args.args[1].endswith("/api/overte/props/spawn")
    assert args.kwargs["json"] == body


@pytest.mark.asyncio
async def test_props_list_filters_by_category_and_compacts():
    from overte_mcp.tools.props import list_props_impl

    payload = {
        "status": "success",
        "props": [
            {
                "id": "a",
                "name": "A",
                "category": "furniture",
                "description": "d",
                "parts": [{}, {}],
            },
            {
                "id": "b",
                "name": "B",
                "category": "nature",
                "description": "e",
                "parts": [{}],
                "recolorable": False,
            },
        ],
        "errors": ["bad"],
        "categories": ["furniture", "nature"],
    }
    with patch("httpx.AsyncClient.request", new_callable=AsyncMock) as mock_req:
        mock_req.return_value = httpx.Response(200, json=payload)
        result = await list_props_impl("nature")
    assert result["props"] == [
        {
            "id": "b",
            "name": "B",
            "category": "nature",
            "description": "e",
            "parts": 1,
            "recolorable": False,
        }
    ]
    assert result["errors"] == ["bad"]
    assert result["categories"] == ["furniture", "nature"]


@pytest.mark.asyncio
async def test_props_list_backend_error_passthrough():
    from overte_mcp.tools.props import list_props_impl

    with patch("httpx.AsyncClient.request", new_callable=AsyncMock) as mock_req:
        mock_req.return_value = httpx.Response(503, json={"detail": "bridge_not_connected"})
        result = await list_props_impl()
    assert result["status"] == "error"


def test_props_tools_registered():
    import asyncio

    from fastapi.testclient import TestClient

    from overte_mcp.http_server import app
    from overte_mcp.server import mcp

    names = {t.name for t in asyncio.run(mcp.list_tools())}
    assert {"overte_props_list", "overte_prop_spawn"} <= names
    with TestClient(app) as c:
        listed = {t["name"] for t in c.get("/api/tools").json()["tools"]}
        caps = set(c.get("/api/capabilities").json()["tools"])
    assert {"overte_props_list", "overte_prop_spawn"} <= listed
    assert {"overte_props_list", "overte_prop_spawn"} <= caps
