"""WebSocket hub for in-world bridges: one headless agent and one Interface bridge at once.

The bridge script (scripts/overte-mcp-bridge.js) connects back to /api/overte/ws and says
"hello" with its mode:
  agent      headless, runs as a domain persistent script on an assignment-client. Sees the
             whole world, may create entities, has no avatar.
  interface  loaded in the Overte desktop client. Has MyAvatar.

Both can be connected at the same time. Commands go to the agent when it is there, except
avatar-relative ones (get_avatar, and searches without an explicit position), which need the
Interface bridge. A newer bridge of the same mode replaces the older one.

Handshake token: the served bridge script carries ?token=... in its WebSocket URL and the hub
refuses connections without it. The token is persisted under data/ so a running agent keeps
working across backend restarts (the agent only re-fetches the script when it restarts).
This keeps stale bridge copies and stray local clients out; it is not authentication against
someone who can already fetch the script from this server.
"""

from __future__ import annotations

import asyncio
import datetime
import json
import logging
import os
import secrets
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fastapi import WebSocket

logger = logging.getLogger(__name__)

_TOKEN_FILE = Path(__file__).resolve().parent.parent.parent / "data" / ".bridge_token"

# Actions that only work in Interface: avatar access, and server-script status
# (Entities.getServerScriptStatus needs EntityScriptClient, which assignment-client agents do
# not have; calling it there crashes the agent - seen live on Overte 2026.10.1, 2026-12-05).
INTERFACE_ONLY = {"get_avatar", "server_script_status"}


def _load_token() -> str:
    env = os.environ.get("OVERTE_BRIDGE_TOKEN")
    if env:
        return env
    try:
        tok = _TOKEN_FILE.read_text(encoding="utf-8").strip()
        if tok:
            return tok
    except OSError:
        pass
    tok = secrets.token_urlsafe(18)
    try:
        _TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
        _TOKEN_FILE.write_text(tok, encoding="utf-8")
    except OSError:
        logger.warning(
            "could not persist bridge token to %s; it will change on restart", _TOKEN_FILE
        )
    return tok


@dataclass
class Bridge:
    ws: WebSocket
    info: dict[str, Any] = field(default_factory=dict)

    @property
    def mode(self) -> str | None:
        return self.info.get("mode")


class BridgeHub:
    def __init__(self) -> None:
        self.token = _load_token()
        self.require_token = os.environ.get("OVERTE_BRIDGE_REQUIRE_TOKEN", "1") != "0"
        self._by_ws: dict[int, Bridge] = {}
        self._pending: dict[str, asyncio.Future] = {}

    # -- state -------------------------------------------------------------------------
    def _ready(self) -> dict[str, Bridge]:
        """Bridges that have said hello, keyed by mode."""
        out: dict[str, Bridge] = {}
        for b in self._by_ws.values():
            if b.mode:
                out[b.mode] = b
        return out

    def connected(self) -> bool:
        return bool(self._by_ws)

    def has(self, mode: str) -> bool:
        return mode in self._ready()

    def primary(self) -> Bridge | None:
        ready = self._ready()
        if "agent" in ready:
            return ready["agent"]
        if "interface" in ready:
            return ready["interface"]
        # Connected but no hello yet.
        return next(iter(self._by_ws.values()), None)

    def status(self) -> dict[str, Any]:
        p = self.primary()
        return {
            "connected": self.connected(),
            "bridge": dict(p.info) if p else None,
            "bridges": {m: dict(b.info) for m, b in self._ready().items()},
        }

    # -- routing -----------------------------------------------------------------------
    def pick(self, action: str, payload: dict[str, Any]) -> Bridge | None:
        ready = self._ready()
        if action in INTERFACE_ONLY:
            return ready.get("interface")
        if action == "find_nearby" and not payload.get("position") and "interface" in ready:
            return ready["interface"]
        return self.primary()

    async def send(
        self, action: str, payload: dict[str, Any], timeout: float = 5.0
    ) -> dict[str, Any] | None:
        bridge = self.pick(action, payload)
        if bridge is None:
            return None
        req_id = str(uuid.uuid4())
        fut = asyncio.get_running_loop().create_future()
        self._pending[req_id] = fut
        try:
            await bridge.ws.send_text(
                json.dumps({"action": action, "request_id": req_id, **payload})
            )
            res = await asyncio.wait_for(fut, timeout=timeout)
            if isinstance(res, dict) and "mode" not in res and bridge.mode:
                res["mode"] = bridge.mode
            return res
        except Exception as e:
            logger.error("bridge command %s failed: %s", action, e)
            return None
        finally:
            self._pending.pop(req_id, None)

    # -- connection lifecycle ----------------------------------------------------------
    def token_ok(self, ws: WebSocket) -> bool:
        if not self.require_token:
            return True
        return secrets.compare_digest(ws.query_params.get("token", ""), self.token)

    def attach(self, ws: WebSocket) -> Bridge:
        b = Bridge(ws, {"connected_at": datetime.datetime.now(datetime.timezone.utc).isoformat()})
        self._by_ws[id(ws)] = b
        return b

    async def hello(self, ws: WebSocket, data: dict[str, Any]) -> None:
        b = self._by_ws.get(id(ws))
        if b is None:
            return
        mode = data.get("mode")
        # A newer bridge of the same mode replaces the older one.
        for key, other in list(self._by_ws.items()):
            if other is not b and other.mode == mode:
                self._by_ws.pop(key, None)
                try:
                    await other.ws.close(code=4000)
                except Exception:
                    pass
        b.info.update({k: v for k, v in data.items() if k != "type"})

    def deliver(self, data: dict[str, Any]) -> None:
        fut = self._pending.get(data.get("request_id") or "")
        if fut is not None and not fut.done():
            fut.set_result(data)

    def detach(self, ws: WebSocket) -> None:
        self._by_ws.pop(id(ws), None)


hub = BridgeHub()
