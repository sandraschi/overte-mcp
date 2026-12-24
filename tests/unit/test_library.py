"""The shared ~/.xr-library: file format, storage rules and REST routes."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from overte_mcp import library
from overte_mcp.http_server import app
from overte_mcp.library import Library, LibraryError

CASES = json.loads(
    (Path(__file__).resolve().parents[1] / "fixtures" / "xr-library" / "cases.json").read_text(
        encoding="utf-8"
    )
)
HOME = {"name": "Home", "platform": "overte", "address": "hifi://localhost/0,1,0"}
URL = "/api/overte/library"


@pytest.fixture
def lib(tmp_path, monkeypatch):
    bundled = tmp_path / "bundled"
    (bundled / "locations").mkdir(parents=True)
    doc = {"format": "xr-location", "format_version": 1, "id": "sandbox", "revision": 1, **HOME}
    (bundled / "locations" / "sandbox.json").write_text(json.dumps(doc), encoding="utf-8")
    monkeypatch.setenv("XR_LIBRARY_DIR", str(tmp_path / "user"))
    monkeypatch.setattr(library, "shipped_dir", lambda name: bundled / name)
    return Library()


def section(data):
    return "projects" if data["format"] == "xr-project" else "locations"


@pytest.mark.parametrize("case", CASES["valid"], ids=lambda c: c["why"])
def test_valid_files_are_accepted_unchanged(case):
    text = json.dumps(case["data"], ensure_ascii=False)
    assert library.parse(text, section(case["data"]), case["id"]) == case["data"]


@pytest.mark.parametrize("case", CASES["invalid"], ids=lambda c: c["why"])
def test_invalid_files_are_refused_with_the_reason(case):
    text = case.get("raw") or json.dumps(case["data"], ensure_ascii=False)
    with pytest.raises(LibraryError) as e:
        library.parse(text, case["section"], case["id"])
    assert e.value.code == case["code"], str(e.value)


def test_default_folder_is_in_the_home_directory(monkeypatch, tmp_path):
    monkeypatch.delenv("XR_LIBRARY_DIR", raising=False)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    assert Library().root == tmp_path / ".xr-library"


def test_save_creates_then_updates_with_revision(lib):
    a = lib.save("locations", "home", HOME, revision=None)
    assert (a["revision"], a["id"], a["format"]) == (1, "home", "xr-location")
    assert a["created_at"] == a["updated_at"] and a["created_at"].endswith("Z")
    b = lib.save("locations", "home", {**HOME, "name": "Home 2"}, revision=1)
    assert (b["revision"], b["name"], b["created_at"]) == (2, "Home 2", a["created_at"])
    on_disk = json.loads((lib.root / "locations" / "home.json").read_text(encoding="utf-8"))
    assert on_disk == b
    assert [p.name for p in (lib.root / "locations").iterdir()] == ["home.json"]


def test_stale_or_missing_revision_does_not_overwrite(lib):
    lib.save("locations", "home", HOME, revision=None)
    for revision in (None, 7):
        with pytest.raises(LibraryError) as e:
            lib.save("locations", "home", {**HOME, "name": "Lost"}, revision=revision)
        assert e.value.code == "conflict"
    assert lib.get("locations", "home")[0]["name"] == "Home"


def test_updating_something_that_is_gone_is_not_a_create(lib):
    with pytest.raises(LibraryError) as e:
        lib.save("locations", "home", HOME, revision=3)
    assert e.value.code == "not_found"


def test_update_keeps_fields_this_version_does_not_know(lib):
    folder = lib.root / "locations"
    folder.mkdir(parents=True)
    doc = {"format": "xr-location", "format_version": 1, "id": "home", "revision": 4, **HOME}
    # utf-8-sig: Notepad and PowerShell 5.1 write a byte order mark
    (folder / "home.json").write_text(json.dumps({**doc, "future": [1]}), encoding="utf-8-sig")
    saved = lib.save("locations", "home", {"name": "New"}, revision=4)
    assert saved["future"] == [1] and saved["revision"] == 5
    assert saved["address"] == HOME["address"]


def test_none_removes_an_optional_field(lib):
    lib.save("locations", "home", {**HOME, "notes": "x"}, revision=None)
    assert "notes" not in lib.save("locations", "home", {"notes": None}, revision=1)


def test_one_bad_file_does_not_hide_the_others(lib):
    lib.save("locations", "home", HOME, revision=None)
    (lib.root / "locations" / "broken.json").write_text("{", encoding="utf-8")
    items, errors = lib.list("locations")
    assert [(i["id"], i["source"]) for i in items] == [("home", "user"), ("sandbox", "bundled")]
    assert [(e["file"], e["code"]) for e in errors] == [("broken.json", "bad_json")]


def test_an_unreadable_file_is_never_overwritten(lib):
    (lib.root / "locations").mkdir(parents=True)
    f = lib.root / "locations" / "home.json"
    f.write_text("{", encoding="utf-8")
    with pytest.raises(LibraryError):
        lib.save("locations", "home", HOME, revision=None)
    assert f.read_text() == "{"


def test_editing_a_bundled_item_saves_a_copy_and_deleting_restores_it(lib):
    lib.save("locations", "sandbox", {"name": "Mine"}, revision=1)
    doc, source = lib.get("locations", "sandbox")
    assert (doc["name"], source) == ("Mine", "user")
    lib.delete("locations", "sandbox")
    assert lib.get("locations", "sandbox")[1] == "bundled"
    with pytest.raises(LibraryError) as e:
        lib.delete("locations", "sandbox")
    assert e.value.code == "read_only"


def test_shipped_locations_are_valid():
    items, errors = Library().list("locations")
    assert not [e for e in errors if e["source"] == "bundled"]
    assert "local-sandbox" in {i["id"] for i in items}


def test_routes_round_trip(lib):
    c = TestClient(app)
    r = c.put(f"{URL}/locations/home", json={"fields": HOME})
    assert r.status_code == 200 and r.json()["item"]["revision"] == 1
    r = c.put(f"{URL}/locations/home", json={"fields": {"tags": ["a"]}, "revision": 1})
    assert r.json()["item"]["tags"] == ["a"]
    listed = c.get(f"{URL}/locations").json()
    assert [i["id"] for i in listed["items"]] == ["home", "sandbox"]
    assert listed["folder"] == str(lib.root / "locations")
    assert c.get(f"{URL}/locations/home").json()["item"]["address"] == HOME["address"]
    assert c.delete(f"{URL}/locations/home").status_code == 400  # confirm missing
    assert c.delete(f"{URL}/locations/home?confirm=true").status_code == 200
    assert c.get(f"{URL}/locations/home").status_code == 404


@pytest.mark.parametrize(
    ("item", "body", "status"),
    [
        ("home", {"fields": {**HOME, "address": "javascript:alert(1)"}}, 422),
        ("CON", {"fields": HOME}, 422),
        ("home", {"fields": HOME, "revision": 2}, 404),
        ("sandbox", {"fields": HOME}, 409),
        ("home", {"fields": {**HOME, "revision": 9}}, 422),
    ],
)
def test_route_errors_have_a_status_and_a_reason(lib, item, body, status):
    r = TestClient(app).put(f"{URL}/locations/{item}", json=body)
    assert r.status_code == status and len(r.json()["detail"]) > 10


def test_unknown_section_is_404(lib):
    assert TestClient(app).get(f"{URL}/avatars").status_code == 404


def test_projects_are_listed_with_a_count(lib):
    (lib.root / "projects").mkdir(parents=True)
    p = CASES["valid"][0]["data"]
    (lib.root / "projects" / f"{p['id']}.json").write_text(json.dumps(p), encoding="utf-8")
    [item] = TestClient(app).get(f"{URL}/projects").json()["items"]
    assert item["object_count"] == 2 and "objects" not in item


async def test_mcp_tools_reach_the_routes(lib, monkeypatch):
    """The tools through the real app: save, change, list, delete."""
    import httpx

    from overte_mcp import server
    from overte_mcp.tools import world

    real = httpx.AsyncClient
    monkeypatch.setattr(
        world.httpx, "AsyncClient", lambda **k: real(transport=httpx.ASGITransport(app=app), **k)
    )
    r = await server.overte_location_save("hub", name="Hub", address="hifi://overte_hub")
    assert r["success"] and r["data"]["item"]["platform"] == "overte"
    r = await server.overte_location_save("hub", tags=["meet"], revision=1)
    assert r["data"]["item"]["name"] == "Hub" and r["data"]["item"]["revision"] == 2
    r = await server.overte_location_save("hub", name="Lost")
    assert not r["success"] and "revision 2" in r["message"]
    r = await server.overte_library_list()
    assert [i["id"] for i in r["data"]["items"]] == ["sandbox", "hub"]
    assert not (await server.overte_library_delete("locations", "hub"))["success"]
    assert (await server.overte_library_delete("locations", "hub", confirm=True))["success"]
    r = await server.overte_library_get("locations", "../../x")
    assert not r["success"]
