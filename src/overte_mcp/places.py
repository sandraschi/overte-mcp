"""Overte's live directory of public places, the one the Places app in the client reads.

Everything in it is written by strangers. Text is cleaned and shortened, addresses must match the
strict hifi:// pattern, and thumbnail URLs are left out: loading them would show the user's IP
address to whoever runs that server. Fetched on request only and kept for a minute.
"""

from __future__ import annotations

import os
import time
import unicodedata
from collections import Counter
from typing import Any, Literal

import httpx

from .library import is_address

Rating = Literal["everyone", "teen", "all"]
_SHOWN: dict[str, set[str]] = {"everyone": {"everyone"}, "teen": {"everyone", "teen"}}
_RATINGS = {"everyone", "teen", "mature", "adult"}
_CACHE_S = 60.0
_MAX_BYTES = 5_000_000
_transport: httpx.AsyncBaseTransport | None = None  # tests put a MockTransport here
_cache: tuple[float, str, list[dict[str, Any]]] | None = None


class DirectoryError(Exception):
    pass


def clear_cache() -> None:
    global _cache
    _cache = None


def directory_url() -> str:
    return os.environ.get("OVERTE_DIRECTORY_URL", "https://mv.overte.org/server").rstrip("/")


def _clean(v: Any, limit: int) -> str:
    """One line of plain text: no control or text-direction characters."""
    if not isinstance(v, str):
        return ""
    v = "".join(" " if c.isspace() else c for c in v[: limit * 4])
    v = "".join(c for c in v if unicodedata.category(c) not in ("Cc", "Cf", "Cs", "Co"))
    return " ".join(v.split())[:limit]


def _count(v: Any) -> int:
    return v if type(v) is int and v > 0 else 0


def _place(raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    name = _clean(raw.get("name"), 100)
    if not name:
        return None
    domain = raw["domain"] if isinstance(raw.get("domain"), dict) else {}
    description = _clean(raw.get("description"), 500)
    if description == f"A place in {name}":
        description = ""  # the directory's default text
    address = f"hifi://{raw['address']}" if isinstance(raw.get("address"), str) else None
    rating = raw.get("maturity")
    return {
        "name": name,
        "description": description,
        "rating": rating if rating in _RATINGS else "unrated",
        "people": max(_count(domain.get("num_users")), _count(raw.get("current_attendance"))),
        "capacity": _count(domain.get("capacity")) or None,
        "address": address if is_address("overte", address) else None,
        "version": _clean(domain.get("version"), 40),
        "protocol": _clean(domain.get("protocol_version"), 60),
    }


async def _fetch() -> list[dict[str, Any]]:
    global _cache
    base = directory_url()
    if _cache and _cache[1] == base and time.monotonic() - _cache[0] < _CACHE_S:
        return _cache[2]
    try:
        async with httpx.AsyncClient(timeout=15.0, transport=_transport) as client:
            r = await client.get(
                f"{base}/api/v1/places", params={"status": "online", "per_page": 1000}
            )
        r.raise_for_status()
        if len(r.content) > _MAX_BYTES:
            raise ValueError("the reply is too large")
        entries = r.json()["data"]["places"]
        if not isinstance(entries, list):
            raise ValueError("the reply has no list of places")
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as e:
        raise DirectoryError(
            f"The Overte directory at {base} did not give a usable answer: {type(e).__name__} {e}"
        ) from e
    found = [p for p in map(_place, entries) if p]
    common = Counter(p["protocol"] for p in found if p["protocol"]).most_common(1)
    for p in found:
        # Overte clients can only join domains that speak the same protocol version. The
        # installed client's version is not known here, so this compares with most places.
        p["common_protocol"] = bool(common) and p.pop("protocol") == common[0][0]
        p.pop("protocol", None)
    found.sort(key=lambda p: (-p["people"], not p["description"], p["name"].casefold()))
    _cache = (time.monotonic(), base, found)
    return found


async def browse(rating: Rating) -> dict[str, Any]:
    found = await _fetch()
    shown = [p for p in found if rating == "all" or p["rating"] in _SHOWN[rating]]
    return {
        "places": shown,
        "hidden_by_rating": len(found) - len(shown),
        "people_online": sum(p["people"] for p in found),
        "directory": directory_url(),
    }
