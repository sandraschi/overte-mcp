"""Local backup restore: members must stay inside their depot (no zip slip)."""

import zipfile

import pytest
from fastapi.testclient import TestClient

from overte_mcp import http_server


@pytest.fixture()
def depots(monkeypatch, tmp_path):
    backups = tmp_path / "backups"
    backups.mkdir()
    scripts = tmp_path / "root" / "depot" / "scripts"
    scripts.mkdir(parents=True)
    monkeypatch.setattr(http_server, "_BACKUPS_DIR", backups)
    monkeypatch.setattr(http_server, "_SCRIPTS_DEPOT", scripts)
    monkeypatch.setattr(http_server, "_MODELS_DEPOT", tmp_path / "root" / "depot" / "models")
    monkeypatch.setattr(http_server, "_TEXTURES_DEPOT", tmp_path / "root" / "depot" / "textures")
    monkeypatch.setattr(http_server, "_tracked_entities", {"keep": {"id": "keep"}})
    return tmp_path, backups, scripts


def _zip(path, members):
    with zipfile.ZipFile(path, "w") as zf:
        for name, data in members:
            zf.writestr(name, data)


def _files(root):
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())


def test_restore_writes_members_inside_the_depot(depots):
    tmp, backups, scripts = depots
    _zip(backups / "ok.zip", [("scripts/a.js", "// a"), ("scripts/sub/b.js", "// b")])
    with TestClient(http_server.app) as c:
        r = c.post("/api/overte/backups/ok.zip/restore")
    assert r.status_code == 200, r.text
    assert r.json()["files_restored"] == 2
    assert (scripts / "a.js").read_text() == "// a"
    assert (scripts / "sub" / "b.js").read_text() == "// b"


@pytest.mark.parametrize(
    "evil",
    ["scripts/../../escaped.js", "scripts/../../../escaped.js", "models/../scripts/../../x.js"],
)
def test_restore_refuses_parent_traversal(depots, evil):
    tmp, backups, scripts = depots
    _zip(backups / "evil.zip", [("scripts/good.js", "// good"), (evil, "pwned")])
    before = _files(tmp)
    with TestClient(http_server.app) as c:
        r = c.post("/api/overte/backups/evil.zip/restore")
    assert r.status_code == 400, r.text
    assert evil in r.json()["detail"]
    assert _files(tmp) == before  # nothing written, not even the good member
    assert http_server._tracked_entities == {"keep": {"id": "keep"}}


def test_restore_refuses_absolute_member(depots):
    tmp, backups, scripts = depots
    target = tmp / "outside" / "abs.js"
    evil = f"scripts/{target.as_posix()}"  # scripts//tmp/.../abs.js
    assert "//" in evil
    _zip(backups / "abs.zip", [("tracked_entities.json", "{}"), (evil, "pwned")])
    before = _files(tmp)
    with TestClient(http_server.app) as c:
        r = c.post("/api/overte/backups/abs.zip/restore")
    assert r.status_code == 400, r.text
    assert evil in r.json()["detail"]
    assert not target.exists()
    assert _files(tmp) == before
    assert http_server._tracked_entities == {"keep": {"id": "keep"}}


@pytest.mark.parametrize(
    "evil",
    [
        "scripts\\..\\..\\x.js",  # backslash: a path separator on Windows
        "scripts/C:/x.js",  # drive-letter segment
        "../x.js",  # top-level traversal, no known depot prefix
        "/x.js",  # top-level absolute
        "C:/x.js",  # top-level drive letter
        "weird\\x.js",  # backslash outside a depot prefix
    ],
)
def test_restore_refuses_unsafe_member_names(depots, evil):
    tmp, backups, scripts = depots
    _zip(backups / "evil.zip", [("scripts/good.js", "// good"), (evil, "pwned")])
    before = _files(tmp)
    with TestClient(http_server.app) as c:
        r = c.post("/api/overte/backups/evil.zip/restore")
    assert r.status_code == 400, r.text
    assert evil in r.json()["detail"]
    assert _files(tmp) == before
    assert http_server._tracked_entities == {"keep": {"id": "keep"}}


def test_restore_still_skips_unknown_safe_names(depots):
    tmp, backups, scripts = depots
    _zip(backups / "ok.zip", [("scripts/a.js", "// a"), ("README.txt", "hi"), ("extra/x.js", "x")])
    with TestClient(http_server.app) as c:
        r = c.post("/api/overte/backups/ok.zip/restore")
    assert r.status_code == 200, r.text
    assert r.json()["files_restored"] == 1


@pytest.mark.parametrize("bad", ["{not json", "[1, 2]", '"text"'])
def test_restore_refuses_bad_tracked_entities_before_writing(depots, bad):
    tmp, backups, scripts = depots
    _zip(backups / "bad.zip", [("scripts/good.js", "// good"), ("tracked_entities.json", bad)])
    before = _files(tmp)
    with TestClient(http_server.app) as c:
        r = c.post("/api/overte/backups/bad.zip/restore")
    assert r.status_code == 400, r.text
    assert "tracked_entities.json" in r.json()["detail"]
    assert _files(tmp) == before
    assert http_server._tracked_entities == {"keep": {"id": "keep"}}
