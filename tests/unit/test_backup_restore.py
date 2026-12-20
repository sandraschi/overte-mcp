"""Local backup restore: members must stay inside their depot (no zip slip)."""

import os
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
    """Write members with their names exactly as given. ZipInfo() turns os.sep into "/" on
    Windows, which would rewrite the backslash cases these tests are about."""
    with zipfile.ZipFile(path, "w") as zf:
        for name, data in members:
            info = zipfile.ZipInfo(name)
            info.filename = name
            zf.writestr(info, data)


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
    # POSIX: scripts//tmp/.../abs.js (absolute). Windows: scripts/C:/.../abs.js (drive anchor).
    evil = f"scripts/{target.as_posix()}"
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
        pytest.param(
            "weird\\x.js",  # backslash outside a depot prefix
            marks=pytest.mark.skipif(
                os.sep == "\\",
                reason="zipfile reads it as weird/x.js on Windows: a safe name, skipped",
            ),
        ),
    ],
)
def test_restore_refuses_unsafe_member_names(depots, evil):
    tmp, backups, scripts = depots
    _zip(backups / "evil.zip", [("scripts/good.js", "// good"), (evil, "pwned")])
    before = _files(tmp)
    with TestClient(http_server.app) as c:
        r = c.post("/api/overte/backups/evil.zip/restore")
    assert r.status_code == 400, r.text
    # zipfile turns os.sep into "/" when it reads member names, so on Windows the
    # refusal names the normalised member.
    assert evil.replace(os.sep, "/") in r.json()["detail"] or evil in r.json()["detail"]
    assert _files(tmp) == before
    assert http_server._tracked_entities == {"keep": {"id": "keep"}}


def test_windows_backslash_member_outside_depot_is_skipped_not_written(depots):
    """On Windows a top-level backslash name reads back as a plain nested name under an
    unknown prefix: nothing may be written for it, and the known member still restores."""
    if os.sep != "\\":
        pytest.skip("Windows-only behaviour of zipfile name normalisation")
    tmp, backups, scripts = depots
    _zip(backups / "w.zip", [("scripts/good.js", "// good"), ("weird\\x.js", "pwned")])
    with TestClient(http_server.app) as c:
        r = c.post("/api/overte/backups/w.zip/restore")
    assert r.status_code == 200, r.text
    assert not (tmp / "weird").exists()
    assert not (scripts.parent / "weird").exists()
    assert (scripts / "good.js").read_text() == "// good"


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
