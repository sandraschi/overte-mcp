"""Saved projects and locations in ~/.xr-library, a folder shared with xrcraft.

One JSON file per item (format version 1, see docs/superpowers/specs/2026-12-22-projects-
locations-design.md). The apps share the format, not code: tests/fixtures/xr-library holds the
cases both must accept and refuse. Read-only examples ship in data/projects and data/locations;
saving over one writes a copy to the user's folder, which then takes its place.
"""

from __future__ import annotations

import datetime
import json
import math
import os
import re
import threading
import uuid
from pathlib import Path
from typing import Any

from .paths import shipped_dir

FORMATS = {"projects": "xr-project", "locations": "xr-location"}
FORMAT_VERSION = 1
MAX_OBJECTS = 200
MAX_FILE_BYTES = 5_000_000
MANAGED = {"format", "format_version", "id", "revision", "created_at", "updated_at"}

_ID = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
_DEVICES = {"con", "prn", "aux", "nul"} | {f"{d}{n}" for d in ("com", "lpt") for n in range(10)}
# The address is handed to another program: fixed schemes, and nothing a shell or HTML reacts to.
_ADDRESS = {
    "overte": re.compile(r"hifi://[A-Za-z0-9\[][A-Za-z0-9._~:\[\]\-+,/@]{0,499}"),
    "resonite": re.compile(r"(resrec|ressession)://[A-Za-z0-9._~:\-+,/@]{1,500}"),
}
_KINDS = {
    "box", "sphere", "cylinder", "cone", "torus", "light", "text", "image", "web", "model", "group",
}  # fmt: skip
_OVERTE_KIND = re.compile(r"overte:[A-Z][A-Za-z]{0,63}")
_DEPOT = re.compile(r"depot:(models|textures|scripts)/[^/\\\x00-\x1f]{1,200}")
_URL = re.compile(r"(https?|file|atp):[^\s\x00-\x1f]{1,4000}")
# Overte properties the typed fields own, plus those only Overte may set.
OVERTE_RESERVED = {
    "type", "name", "position", "rotation", "localPosition", "localRotation", "dimensions",
    "localDimensions", "parentID", "color", "text", "modelURL", "imageURL", "sourceUrl", "script",
    "serverScripts", "id", "created", "age", "ageAsText", "lastEdited", "lastEditedBy",
    "clientOnly", "avatarEntity", "localEntity", "entityHostType", "owningAvatarID", "queryAACube",
    "boundingBox", "naturalDimensions", "naturalPosition", "renderInfo", "cloneOriginID",
    "simulationOwner",
}  # fmt: skip


class LibraryError(Exception):
    """`code` is stable and shared with xrcraft; the message is for people."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


# -- Validation -----------------------------------------------------------------------------


def check_id(item_id: Any) -> str:
    ok = isinstance(item_id, str) and len(item_id) <= 64 and _ID.fullmatch(item_id)
    if not ok or item_id in _DEVICES:
        raise LibraryError(
            "bad_id",
            f"{item_id!r} is not a usable id: use lower-case letters, digits and single dashes, "
            "at most 64 characters, and no Windows device name such as 'con'.",
        )
    return item_id


def is_address(platform: str, address: Any) -> bool:
    return isinstance(address, str) and bool(_ADDRESS[platform].fullmatch(address))


def _need(d: dict, key: str, where: str) -> Any:
    if d.get(key) is None:
        raise LibraryError("missing_field", f"{where}: '{key}' is missing.")
    return d[key]


def _bad(where: str, key: str, rule: str) -> LibraryError:
    return LibraryError("bad_field", f"{where}: '{key}' must be {rule}.")


def _number(v: Any) -> bool:
    return isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v)


def _numbers(d: dict, key: str, n: int, where: str, low: float = -1e9, high: float = 1e9) -> list:
    v = d[key]
    if not (
        isinstance(v, list) and len(v) == n and all(_number(x) and low <= x <= high for x in v)
    ):
        raise _bad(where, key, f"{n} numbers in the allowed range")
    return v


def _text(d: dict, key: str, limit: int, where: str) -> None:
    if d.get(key) is not None and not (isinstance(d[key], str) and len(d[key]) <= limit):
        raise _bad(where, key, f"text of at most {limit} characters")


def _check_common(doc: dict, section: str, file_id: str) -> None:
    version = doc.get("format_version")
    if doc.get("format") != FORMATS[section] or type(version) is not int or version < 1:
        raise LibraryError(
            "bad_format", f"Not a {FORMATS[section]} file with a whole-number format_version."
        )
    if version > FORMAT_VERSION:
        raise LibraryError(
            "newer_version",
            f"Made by a newer version (format {version}; this app reads {FORMAT_VERSION}).",
        )
    if check_id(_need(doc, "id", "file")) != file_id:
        raise LibraryError(
            "id_mismatch", f"The id '{doc['id']}' differs from the file name '{file_id}'."
        )
    name = _need(doc, "name", "file")
    _text(doc, "name", 200, "file")
    if not name.strip():
        raise _bad("file", "name", "text that is not blank")
    for key in ("description", "notes"):
        _text(doc, key, 4000, "file")
    for key in ("created_at", "updated_at"):
        _text(doc, key, 40, "file")
    tags = doc.get("tags", [])
    if not (
        isinstance(tags, list)
        and len(tags) <= 50
        and all(isinstance(t, str) and 0 < len(t) <= 50 for t in tags)
    ):
        raise _bad("file", "tags", "a list of at most 50 short texts")
    revision = _need(doc, "revision", "file")
    if type(revision) is not int or revision < 1:
        raise _bad("file", "revision", "a whole number from 1")


def _check_location(doc: dict) -> None:
    platform = _need(doc, "platform", "location")
    if platform not in _ADDRESS:
        raise _bad("location", "platform", "'overte' or 'resonite'")
    if not is_address(platform, _need(doc, "address", "location")):
        scheme = "hifi://" if platform == "overte" else "resrec:// or ressession://"
        raise LibraryError(
            "bad_address", f"The address must start with {scheme} and have no spaces or quotes."
        )
    view = doc.get("map_view")
    if view is not None:
        if not isinstance(view, dict):
            raise _bad("location", "map_view", "an object with center and radius")
        _need(view, "center", "map_view")
        _numbers(view, "center", 3, "map_view")
        if not (_number(_need(view, "radius", "map_view")) and 0 < view["radius"] <= 1e6):
            raise _bad("map_view", "radius", "a number above 0")


def is_url(value: Any) -> bool:
    return isinstance(value, str) and bool(_URL.fullmatch(value) or _DEPOT.fullmatch(value))


def _check_url(value: Any, where: str) -> None:
    if not is_url(value):
        raise LibraryError(
            "bad_url", f"{where}: use an http(s), atp or file URL, or depot:models/<file>."
        )


def _check_object(o: dict, where: str) -> None:
    kind = _need(o, "kind", where)
    if not isinstance(kind, str) or not (kind in _KINDS or _OVERTE_KIND.fullmatch(kind)):
        raise LibraryError("bad_kind", f"{where}: unknown kind {kind!r}.")
    _text(o, "name", 200, where)
    _need(o, "position", where)
    _numbers(o, "position", 3, where)
    if o.get("rotation") is not None:
        q = _numbers(o, "rotation", 4, where, -1.001, 1.001)
        if abs(math.sqrt(sum(x * x for x in q)) - 1) > 0.01:
            raise _bad(where, "rotation", "a unit quaternion [x, y, z, w]")
    if kind != "group" or o.get("size") is not None:
        _need(o, "size", where)
        _numbers(o, "size", 3, where, low=1e-6)
    if o.get("color") is not None:
        _numbers(o, "color", 3, where, 0, 1)
    _text(o, "text", 20_000, where)
    if kind in ("model", "image", "web"):
        _need(o, "url", where)
    for key in ("url", "script", "server_script"):
        if o.get(key) is not None:
            _check_url(o[key], f"{where} {key}")
    extra = o.get("overte")
    if extra is not None:
        if not isinstance(extra, dict):
            raise _bad(where, "overte", "an object")
        clash = sorted(OVERTE_RESERVED & extra.keys())
        if clash:
            raise LibraryError(
                "overte_conflict", f"{where}: the overte block may not set {', '.join(clash)}."
            )


def _check_project(doc: dict) -> None:
    _need(doc, "bounds", "project")
    _numbers(doc, "bounds", 3, "project", low=0)
    objects = _need(doc, "objects", "project")
    if (
        not isinstance(objects, list)
        or not objects
        or not all(isinstance(o, dict) for o in objects)
    ):
        raise _bad("project", "objects", "a list with at least one object")
    if len(objects) > MAX_OBJECTS:
        raise LibraryError(
            "too_many_objects", f"{len(objects)} objects; a project holds at most {MAX_OBJECTS}."
        )
    parents: dict[str, Any] = {}
    for o in objects:
        oid = check_id(_need(o, "id", "object"))
        if oid in parents:
            raise LibraryError("duplicate_id", f"Two objects have the id '{oid}'.")
        parents[oid] = o.get("parent")
        _check_object(o, f"object '{oid}'")
    for oid, parent in parents.items():
        if parent is not None and (not isinstance(parent, str) or parent not in parents):
            raise LibraryError("unknown_parent", f"'{oid}' has an unknown parent {parent!r}.")
    for oid in parents:
        seen, cur = set(), oid
        while cur is not None:
            if cur in seen:
                raise LibraryError("parent_cycle", f"'{oid}' is inside its own parent chain.")
            seen.add(cur)
            cur = parents[cur]


def _refuse_constant(name: str) -> Any:
    raise ValueError(f"{name} is not allowed")


def _finite_float(text: str) -> float:
    v = float(text)
    if not math.isfinite(v):
        raise ValueError(f"{text} is too large")
    return v


def parse(text: str, section: str, file_id: str) -> dict[str, Any]:
    """Validated document, unknown fields included. Raises LibraryError."""
    try:
        doc = json.loads(text, parse_constant=_refuse_constant, parse_float=_finite_float)
    except (ValueError, RecursionError) as e:
        raise LibraryError("bad_json", f"Not readable as JSON: {e}") from e
    if not isinstance(doc, dict):
        raise LibraryError("bad_json", "The file must hold one JSON object.")
    _check_common(doc, section, file_id)
    if section == "projects":
        _check_project(doc)
    else:
        _check_location(doc)
    return doc


# -- Storage --------------------------------------------------------------------------------

_write_lock = threading.Lock()


def _now() -> str:
    return datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class Library:
    def __init__(self) -> None:
        env = os.environ.get("XR_LIBRARY_DIR")
        self.root = Path(env).expanduser() if env else Path.home() / ".xr-library"

    def folder(self, section: str) -> Path:
        return self.root / section

    def _read(self, path: Path, section: str) -> dict[str, Any]:
        try:
            if path.stat().st_size > MAX_FILE_BYTES:
                raise LibraryError("too_large", "The file is larger than 5 MB.")
            text = path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError as e:
            raise LibraryError("bad_json", "The file is not UTF-8 text.") from e
        except OSError as e:
            raise LibraryError("unreadable", f"Cannot read the file: {e.strerror}") from e
        return parse(text, section, path.stem)

    def list(self, section: str) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
        """(documents with `source`, unreadable files). The user's copy hides a bundled one."""
        found: dict[str, dict[str, Any]] = {}
        errors = []
        for source, folder in (("bundled", shipped_dir(section)), ("user", self.folder(section))):
            for path in sorted(folder.glob("*.json")) if folder.is_dir() else []:
                try:
                    found[path.stem] = {**self._read(path, section), "source": source}
                except LibraryError as e:
                    errors.append(
                        {"file": path.name, "source": source, "code": e.code, "error": str(e)}
                    )
        return sorted(found.values(), key=lambda d: (d["name"].casefold(), d["id"])), errors

    def get(self, section: str, item_id: str) -> tuple[dict[str, Any], str]:
        check_id(item_id)
        for source, folder in (("user", self.folder(section)), ("bundled", shipped_dir(section))):
            path = folder / f"{item_id}.json"
            if path.exists():
                return self._read(path, section), source
        raise LibraryError("not_found", f"There is no '{item_id}' in {section}.")

    def save(
        self, section: str, item_id: str, fields: dict[str, Any], revision: int | None
    ) -> dict[str, Any]:
        """Create (revision None) or change the given fields; a field set to None is removed."""
        check_id(item_id)
        managed = sorted(MANAGED & fields.keys())
        if managed:
            raise LibraryError("bad_field", f"{', '.join(managed)} cannot be set; the app does.")
        with _write_lock:
            try:
                old = self.get(section, item_id)[0]
            except LibraryError as e:
                if e.code != "not_found" or revision is not None:
                    raise
                old = None
            if old and revision != old["revision"]:
                raise LibraryError(
                    "conflict",
                    f"'{item_id}' already exists at revision {old['revision']}. Load it again "
                    "and send that revision to change it, or choose another id.",
                )
            now = _now()
            doc = {
                "format": FORMATS[section],
                "format_version": FORMAT_VERSION,
                "id": item_id,
                "created_at": now,
                **(old or {}),
                **fields,
                "revision": old["revision"] + 1 if old else 1,
                "updated_at": now,
            }
            doc = {k: v for k, v in doc.items() if v is not None}
            text = json.dumps(doc, indent=2, ensure_ascii=False) + "\n"
            parse(text, section, item_id)
            self._write(self.folder(section) / f"{item_id}.json", text)
            return doc

    @staticmethod
    def _write(path: Path, text: str) -> None:
        tmp = path.with_name(f".{path.stem}.{uuid.uuid4().hex[:8]}.tmp")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_text(text, encoding="utf-8", newline="\n")
            os.replace(tmp, path)
        except OSError as e:
            tmp.unlink(missing_ok=True)
            raise LibraryError("write_failed", f"Cannot write {path}: {e.strerror}") from e

    def delete(self, section: str, item_id: str) -> None:
        """Delete the user's file, also when its content is unreadable."""
        check_id(item_id)
        with _write_lock:
            try:
                (self.folder(section) / f"{item_id}.json").unlink()
            except FileNotFoundError:
                self.get(section, item_id)  # raises not_found
                raise LibraryError(
                    "read_only", f"'{item_id}' ships with overte-mcp and cannot be deleted."
                ) from None
            except OSError as e:
                raise LibraryError("write_failed", f"Cannot delete it: {e.strerror}") from e
