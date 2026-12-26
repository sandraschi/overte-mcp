"""overte_sampling_assist plans through the backend LLM proxy (/api/llm/*).

FastMCP 4 has no ctx.sample (MCP SEP-2577), so the tool calls the backend's own proxy.
The backend is faked with an httpx.MockTransport; the tool runs through an in-memory
FastMCP client, as a host would call it.
"""

import json

import httpx
import pytest
from fastmcp import Client

from overte_mcp import server


class _Backend:
    """Fake overte-mcp backend: records requests, answers the three LLM routes."""

    def __init__(self, live=("ollama",), models=None, chat_status=200, reply="1. do the thing"):
        self.live = list(live)
        self.models = models if models is not None else {"ollama": ["qwen3:8b"]}
        self.chat_status = chat_status
        self.reply = reply
        self.requests: list[httpx.Request] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path
        if path == "/api/llm/discover":
            return httpx.Response(
                200,
                json={
                    "providers": [
                        {"name": n, "available": n in self.live}
                        for n in ("ollama", "lmstudio", "vllm")
                    ],
                    "default_provider": self.live[0] if self.live else None,
                },
            )
        if path == "/api/llm/models":
            provider = request.url.params["provider"]
            if provider not in ("ollama", "lmstudio", "vllm"):
                return httpx.Response(400, json={"detail": f"Unknown provider {provider!r}."})
            live = provider in self.live
            return httpx.Response(
                200,
                json={
                    "provider": provider,
                    "models": self.models.get(provider, []) if live else ["local-model"],
                    "live": live,
                },
            )
        if path == "/api/llm/chat":
            if self.chat_status != 200:
                return httpx.Response(self.chat_status, json={"detail": "provider unreachable"})
            body = json.loads(request.content)
            return httpx.Response(
                200,
                json={
                    "reply": self.reply,
                    "provider": body["provider"],
                    "model": body["model"],
                    "live": True,
                },
            )
        return httpx.Response(404)

    def chat_body(self) -> dict:
        chats = [r for r in self.requests if r.url.path == "/api/llm/chat"]
        assert len(chats) == 1
        return json.loads(chats[0].content)

    def paths(self) -> list[str]:
        return [r.url.path for r in self.requests]


@pytest.fixture
def backend(monkeypatch):
    def install(**kwargs) -> _Backend:
        fake = _Backend(**kwargs)
        real = httpx.AsyncClient

        def client(*args, **kw):
            kw["transport"] = httpx.MockTransport(fake.handler)
            return real(*args, **kw)

        monkeypatch.setattr(server.httpx, "AsyncClient", client)
        return fake

    monkeypatch.delenv("OVERTE_MCP_PLAN_PROVIDER", raising=False)
    monkeypatch.delenv("OVERTE_MCP_PLAN_MODEL", raising=False)
    return install


async def _call(**args) -> dict:
    async with Client(server.mcp) as c:
        result = await c.call_tool("overte_sampling_assist", args)
    return result.data


async def test_plans_with_the_first_live_provider_and_model(backend):
    fake = backend(reply="1. overte_domain_status()\n2. overte_prop_spawn(prop='bench')")
    out = await _call(goal="Put a bench in the plaza")

    assert out["success"] is True
    assert out["data"] == {
        "plan": "1. overte_domain_status()\n2. overte_prop_spawn(prop='bench')",
        "llm_used": True,
        "provider": "ollama",
        "model": "qwen3:8b",
    }
    body = fake.chat_body()
    assert body["provider"] == "ollama" and body["model"] == "qwen3:8b"
    # /api/llm/chat ignores the separate `system` field, so the instructions travel as a message.
    assert [m["role"] for m in body["messages"]] == ["system", "user"]
    assert "Put a bench in the plaza" in body["messages"][1]["content"]
    # The model is told about the real tools, not an invented list.
    assert "overte_prop_spawn" in body["messages"][0]["content"]
    assert "overte_entity_spawn" in body["messages"][0]["content"]


async def test_explicit_provider_and_model_skip_discovery(backend):
    fake = backend(live=["lmstudio"], models={"lmstudio": ["a", "b"]})
    out = await _call(goal="x", provider="lmstudio", model="b")

    assert out["success"] is True
    assert out["data"]["provider"] == "lmstudio" and out["data"]["model"] == "b"
    assert fake.paths() == ["/api/llm/chat"]


async def test_env_defaults_are_used(backend, monkeypatch):
    monkeypatch.setenv("OVERTE_MCP_PLAN_PROVIDER", "lmstudio")
    monkeypatch.setenv("OVERTE_MCP_PLAN_MODEL", "qwen3.5-27b")
    fake = backend(live=["ollama", "lmstudio"])
    out = await _call(goal="x")

    assert out["data"]["provider"] == "lmstudio" and out["data"]["model"] == "qwen3.5-27b"
    assert fake.paths() == ["/api/llm/chat"]


async def test_embedding_models_are_not_picked(backend):
    backend(models={"ollama": ["nomic-embed-text:latest", "bge-m3", "gemma4:12b"]})
    out = await _call(goal="x")
    assert out["data"]["model"] == "gemma4:12b"


async def test_no_live_provider_is_an_error_not_a_plan(backend):
    fake = backend(live=[])
    out = await _call(goal="x")

    assert out["success"] is False
    assert "no local LLM" in out["message"]
    assert out["data"]["plan"] is None and out["data"]["llm_used"] is False
    assert "/api/llm/chat" not in fake.paths()


async def test_provider_without_a_live_model_list_is_an_error(backend):
    # The backend answers a dead provider with a curated fallback list (live: false);
    # guessing a model from it would send the chat to something that is not there.
    fake = backend(live=["ollama"])
    out = await _call(goal="x", provider="lmstudio")

    assert out["success"] is False
    assert "lmstudio" in out["message"]
    assert "/api/llm/chat" not in fake.paths()


async def test_only_embedding_models_is_an_error(backend):
    backend(models={"ollama": ["nomic-embed-text"]})
    out = await _call(goal="x")
    assert out["success"] is False
    assert "model" in out["message"]


async def test_chat_failure_is_reported(backend):
    backend(chat_status=502)
    out = await _call(goal="x")

    assert out["success"] is False
    assert "502" in out["message"] and "provider unreachable" in out["message"]
    assert out["data"]["plan"] is None


async def test_empty_reply_is_an_error(backend):
    backend(reply="   ")
    out = await _call(goal="x")
    assert out["success"] is False
    assert "empty" in out["message"]


async def test_backend_down_is_reported(monkeypatch):
    monkeypatch.delenv("OVERTE_MCP_PLAN_PROVIDER", raising=False)
    monkeypatch.delenv("OVERTE_MCP_PLAN_MODEL", raising=False)
    real = httpx.AsyncClient

    def refuse(request):
        raise httpx.ConnectError("connection refused")

    def client(*args, **kw):
        kw["transport"] = httpx.MockTransport(refuse)
        return real(*args, **kw)

    monkeypatch.setattr(server.httpx, "AsyncClient", client)
    out = await _call(goal="x")
    assert out["success"] is False
    assert "backend unreachable" in out["message"]


def test_context_no_longer_offers_sampling():
    """If FastMCP brings ctx.sample back, revisit the tool rather than carry two paths."""
    from fastmcp import Context

    assert not hasattr(Context, "sample")
