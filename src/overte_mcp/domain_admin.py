"""Overte domain-server admin API helpers (HTTP Basic, port 40100 by default).

Two settings endpoints exist and they are not interchangeable:
  /settings.json          domain settings (security/permissions, metaverse, ...)
  /content-settings.json  content settings (persistent scripts, entity server, ...)
A POST of a setting to the wrong one is answered {"status": "success"} and dropped
(found live 2026-12-04), so every write here reads the value back before reporting success.
"""

from __future__ import annotations

import asyncio
import os
from collections.abc import Callable
from typing import Any

import httpx
from fastapi import HTTPException

SETTINGS = "/settings.json"
CONTENT_SETTINGS = "/content-settings.json"


def admin_auth() -> httpx.BasicAuth:
    return httpx.BasicAuth(
        os.environ.get("OVERTE_ADMIN_USER", "admin"),
        os.environ.get("OVERTE_ADMIN_PASSWORD", "admin"),
    )


def admin_base() -> str:
    host = os.environ.get("OVERTE_DOMAIN_HOST", "localhost")
    port = os.environ.get("OVERTE_DOMAIN_ADMIN_PORT", "40100")
    return f"http://{host}:{port}"


def client(timeout: float = 10.0) -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=timeout, auth=admin_auth())


def _raise_for(r: httpx.Response, what: str) -> None:
    if r.status_code == 401:
        raise HTTPException(
            status_code=401,
            detail="domain-server admin API returned 401: set OVERTE_ADMIN_USER / OVERTE_ADMIN_PASSWORD",
        )
    if r.status_code >= 400:
        raise HTTPException(
            status_code=502, detail=f"{what}: domain-server HTTP {r.status_code}: {r.text[:300]}"
        )


async def request(method: str, path: str, *, timeout: float = 10.0, **kw: Any) -> httpx.Response:
    try:
        async with client(timeout) as c:
            r = await c.request(method, f"{admin_base()}{path}", **kw)
    except httpx.HTTPError as e:
        raise HTTPException(
            status_code=502, detail=f"domain_unreachable: {admin_base()} ({e})"
        ) from e
    _raise_for(r, f"{method} {path}")
    return r


async def read_values(path: str) -> dict[str, Any]:
    data = (await request("GET", path)).json()
    return data.get("values", data)


async def write_and_verify(
    path: str,
    body: dict[str, Any],
    check: Callable[[dict[str, Any]], bool],
    what: str,
    attempts: int = 15,
) -> None:
    """POST a settings fragment, then poll until `check(values)` holds.

    The domain-server may restart to apply a change, so read failures while polling are
    expected and retried."""
    await request("POST", path, json=body)
    last: Exception | None = None
    for _ in range(attempts):
        try:
            if check(await read_values(path)):
                return
        except HTTPException as e:
            last = e
        await asyncio.sleep(1.0)
    raise HTTPException(
        status_code=502,
        detail=f"domain-server accepted the {what} write but it did not read back"
        + (f" (last error: {last.detail})" if isinstance(last, HTTPException) else ""),
    )


def rgb01(
    rgb: list[float] | None, default: tuple[float, float, float] = (1.0, 1.0, 1.0)
) -> dict[str, int]:
    """0.0-1.0 floats to Overte's byte-range {red, green, blue}."""
    r, g, b = rgb if rgb and len(rgb) == 3 else default
    return {
        "red": max(0, min(255, round(r * 255))),
        "green": max(0, min(255, round(g * 255))),
        "blue": max(0, min(255, round(b * 255))),
    }


def vec3(v: list[float]) -> dict[str, float]:
    return {"x": float(v[0]), "y": float(v[1]), "z": float(v[2])}
