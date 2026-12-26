"""Data-path resolution: repo data/ in a checkout, the packaged copy in a wheel install."""

import shutil
import subprocess
import tomllib
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from overte_mcp import http_server, paths

REPO = Path(__file__).resolve().parents[2]


def test_checkout_prefers_repo_data():
    assert paths.shipped_dir("props") == REPO / "data" / "props"
    assert paths.shipped_dir("scripts") == REPO / "data" / "scripts"
    assert paths.bridge_file() == REPO / "scripts" / "overte-mcp-bridge.js"
    assert not paths.is_packaged(paths.shipped_dir("scripts"))


def test_missing_repo_falls_back_to_packaged_copy(monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "REPO_ROOT", tmp_path / "no-repo")
    monkeypatch.setattr(paths, "REPO_DATA_DIR", tmp_path / "no-repo" / "data")
    packaged = tmp_path / "pkg" / "_data"
    (packaged / "props").mkdir(parents=True)
    (packaged / "bridge").mkdir()
    (packaged / "bridge" / "overte-mcp-bridge.js").write_text("// bridge")
    monkeypatch.setattr(paths, "PACKAGED_DATA_DIR", packaged)
    assert paths.shipped_dir("props") == packaged / "props"
    assert paths.is_packaged(paths.shipped_dir("props"))
    assert paths.bridge_file() == packaged / "bridge" / "overte-mcp-bridge.js"


def test_script_writes_refused_on_packaged_depot(monkeypatch, tmp_path):
    depot = tmp_path / "_data" / "scripts"
    depot.mkdir(parents=True)
    (depot / "spin.js").write_text("// spin")
    monkeypatch.setattr(paths, "PACKAGED_DATA_DIR", tmp_path / "_data")
    monkeypatch.setattr(http_server, "_SCRIPTS_DEPOT", depot)
    monkeypatch.setattr(http_server, "_SCRIPTS_MANIFEST_PATH", depot / "manifest.json")
    with TestClient(http_server.app) as c:
        r1 = c.post("/api/overte/scripts", json={"name": "new.js", "content": "x"})
        r2 = c.put("/api/overte/scripts", json={"name": "spin.js", "content": "y"})
        r3 = c.delete("/api/overte/scripts/spin.js")
        assert c.get("/api/overte/scripts/spin.js/raw").status_code == 200
    for r in (r1, r2, r3):
        assert r.status_code == 409, r.text
        assert "read-only" in r.json()["detail"]
    assert (depot / "spin.js").read_text() == "// spin"
    assert not (depot / "new.js").exists()


def test_script_write_os_error_is_a_clear_500(monkeypatch, tmp_path):
    depot = tmp_path / "scripts"
    depot.mkdir()
    monkeypatch.setattr(http_server, "_SCRIPTS_DEPOT", depot)
    monkeypatch.setattr(http_server, "_SCRIPTS_MANIFEST_PATH", depot / "manifest.json")

    def boom(*a, **k):
        raise PermissionError("read-only file system")

    monkeypatch.setattr(Path, "write_text", boom)
    with TestClient(http_server.app) as c:
        r = c.post("/api/overte/scripts", json={"name": "new.js", "content": "x"})
    assert r.status_code == 500
    assert "cannot write" in r.json()["detail"]


@pytest.mark.slow
@pytest.mark.skipif(shutil.which("uv") is None, reason="uv not on PATH")
def test_wheel_ships_catalogue_scripts_and_bridge(tmp_path):
    subprocess.run(
        ["uv", "build", "--wheel", "--out-dir", str(tmp_path)],
        cwd=REPO,
        check=True,
        capture_output=True,
        timeout=300,
    )
    version = tomllib.loads((REPO / "pyproject.toml").read_text())["project"]["version"]
    wheel = next(tmp_path.glob(f"overte_mcp-{version}-*.whl"))
    names = set(zipfile.ZipFile(wheel).namelist())
    for want in (
        "overte_mcp/_data/props/catalogue.json",
        "overte_mcp/_data/locations/local-sandbox.json",
        "overte_mcp/_data/scripts/spin.js",
        "overte_mcp/_data/scripts/manifest.json",
        "overte_mcp/_data/scripts/server-heartbeat.js",
        "overte_mcp/_data/bridge/overte-mcp-bridge.js",
    ):
        assert want in names, f"{want} missing from {wheel.name}"


@pytest.mark.slow
@pytest.mark.skipif(shutil.which("uv") is None, reason="uv not on PATH")
def test_wheel_leaves_out_gitignored_e2e_scripts(tmp_path):
    """data/scripts/_e2e-* are leftovers of live e2e runs (gitignored): never ship them."""
    src = tmp_path / "src-tree"
    for rel in ("pyproject.toml", "README.md", "LICENSE"):
        if (REPO / rel).exists():
            (src / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(REPO / rel, src / rel)
    shutil.copytree(REPO / "src", src / "src", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(REPO / "data" / "props", src / "data" / "props")
    shutil.copytree(REPO / "data" / "scripts", src / "data" / "scripts")
    (src / "scripts").mkdir()
    shutil.copy2(REPO / "scripts" / "overte-mcp-bridge.js", src / "scripts")
    (src / "data" / "scripts" / "_e2e-leftover.js").write_text("// e2e")
    out = tmp_path / "dist"
    subprocess.run(
        ["uv", "build", "--wheel", "--out-dir", str(out)],
        cwd=src,
        check=True,
        capture_output=True,
        timeout=300,
    )
    names = zipfile.ZipFile(next(out.glob("*.whl"))).namelist()
    assert "overte_mcp/_data/scripts/spin.js" in names
    assert not [n for n in names if "_e2e-" in n]
