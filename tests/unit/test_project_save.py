"""Saving an area of the world as a project: what is selected, and what goes in the file."""

import json
import math

import httpx
import pytest
from fastapi.testclient import TestClient

from overte_mcp import project_save, server
from overte_mcp.http_server import app
from overte_mcp.library import Library, parse
from overte_mcp.project_save import Area, build, select
from overte_mcp.tools import world as tools_world

ZERO = "{00000000-0000-0000-0000-000000000000}"
AREA = Area(min=[-5, -5], max=[5, 5], y_min=-1, y_max=10)
URL = "/api/overte/library/projects/save"


def ent(eid, x=0.0, y=0.5, z=0.0, parent=ZERO, **kw):
    """An entity the way Overte reports it with every property."""
    e = {
        "id": eid, "name": eid, "type": "Box", "parentID": parent, "entityHostType": "domain",
        "position": {"x": x, "y": y, "z": z}, "rotation": {"x": 0, "y": 0, "z": 0, "w": 1},
        "localPosition": {"x": x, "y": y, "z": z}, "localRotation": {"x": 0, "y": 0, "z": 0, "w": 1},
        "dimensions": {"x": 1, "y": 1, "z": 1}, "registrationPoint": {"x": 0.5, "y": 0.5, "z": 0.5},
        "color": {"red": 255, "green": 0, "blue": 51},
    }  # fmt: skip
    return {**e, **kw}


def local(x, y, z):
    return {"x": x, "y": y, "z": z}


def objects(entities, **kw):
    return {o["id"]: o for o in build(entities, **kw)["objects"]}


# -- selection --------------------------------------------------------------------------------


def test_centre_inside_the_rectangle_and_height_counts():
    items = [ent("in"), ent("out", x=6), ent("high", y=11), ent("edge", x=5, z=-5)]
    assert select(items, AREA) == ["in", "edge"]


def test_children_come_along_from_outside():
    items = [ent("a"), ent("b", x=9, parent="a"), ent("c", x=20, parent="b"), ent("d", x=9)]
    assert select(items, AREA) == ["a", "b", "c"]


def test_a_child_inside_does_not_pull_in_its_parent():
    assert select([ent("p", x=50), ent("c", parent="p")], AREA) == ["c"]


def test_zones_only_when_asked():
    items = [ent("z", type="Zone"), ent("a")]
    assert select(items, AREA) == ["a"]
    assert select(items, AREA, include_zones=True) == ["z", "a"]


def test_excluded_objects_and_what_hangs_only_on_them_stay_out():
    items = [ent("floor"), ent("far", x=9, parent="floor"), ent("near", parent="floor")]
    assert select(items, AREA, exclude={"floor"}) == ["near"]


def test_anchors_of_spawned_copies_are_not_objects():
    items = [ent("k", name="xr-project:den#0a1b2c3d"), ent("a", parent="k")]
    assert select(items, AREA) == ["a"]


def test_parent_loops_do_not_hang():
    assert select([ent("a", x=9, parent="b"), ent("b", parent="a")], AREA) == ["b", "a"]


# -- the file ---------------------------------------------------------------------------------


def test_origin_is_on_the_floor_in_the_middle():
    p = build([ent("a", x=10, y=3), ent("b", x=14, y=4, z=2)])
    assert p["bounds"] == [5, 2, 3]
    by = {o["id"]: o["position"] for o in p["objects"]}
    assert by == {"a": [-2, 0.5, -1], "b": [2, 1.5, 1]}


def test_bounds_follow_rotation_and_registration_point():
    h = math.sin(math.pi / 4)
    e = ent("a", y=0, dimensions=local(4, 2, 1), rotation={"x": 0, "y": h, "z": 0, "w": h},
            registrationPoint=local(0.5, 0, 0.5))  # fmt: skip
    p = build([e])
    assert p["bounds"] == pytest.approx([1, 2, 4])
    assert p["objects"][0]["position"] == pytest.approx([0, 0, 0])
    assert p["objects"][0]["overte"]["registrationPoint"] == local(0.5, 0, 0.5)


def test_a_lamps_reach_does_not_stretch_the_project():
    p = build([ent("a"), ent("lamp", type="Light", dimensions=local(20, 20, 20))])
    assert p["bounds"] == [1, 1, 1]


def test_children_keep_their_place_relative_to_the_parent():
    got = objects([ent("c", x=9, parent="p", localPosition=local(0, 2, 0)), ent("p")])
    assert (got["c"]["parent"], got["c"]["position"]) == ("p", [0, 2, 0])


def test_child_of_something_not_saved_uses_its_world_position():
    c = ent("c", x=3, parent="gone", localPosition=local(99, 99, 99), parentJointIndex=4)
    got = objects([c])["c"]
    assert got["parent"] is None and got["position"] == [0, 0.5, 0]
    assert "parentJointIndex" not in got.get("overte", {})


@pytest.mark.parametrize(
    ("fields", "kind"),
    [
        ({"type": "Box"}, "box"), ({"type": "Shape", "shape": "Cylinder"}, "cylinder"),
        ({"type": "Shape", "shape": "Cube"}, "box"), ({"type": "Shape", "shape": "Hexagon"}, "overte:Shape"),
        ({"type": "ParticleEffect"}, "overte:ParticleEffect"), ({"type": "Empty"}, "group"),
        ({"type": "Model", "modelURL": "https://x.example/a.glb"}, "model"),
    ],
)  # fmt: skip
def test_kinds(fields, kind):
    [o] = build([ent("a", **fields)])["objects"]
    assert o["kind"] == kind
    assert ("shape" in o.get("overte", {})) == (kind == "overte:Shape")


def test_colour_text_and_other_properties_survive():
    e = ent(
        "Sign 1",
        type="Text",
        text="Hi",
        lineHeight=0.2,
        visible=False,
        angularVelocity=local(0, 1, 0),
    )
    o = objects([e])["sign-1"]
    assert (o["name"], o["text"], o["color"]) == ("Sign 1", "Hi", [1.0, 0.0, 0.2])
    assert o["overte"]["lineHeight"] == 0.2 and o["overte"]["visible"] is False
    assert o["overte"]["angularVelocity"] == local(0, 1, 0)


def test_what_belongs_to_the_original_is_not_copied():
    e = ent("a", lifetime=3600, privateUserData="secret", age=5, velocity=local(1, 0, 0), localVelocity=local(1, 0, 0),
            portalExitID="{abc}", renderWithZones=["{z}"], faceCamera=False, collidesWith="static,", href="",
            originalTextures="{}", naturalDimensions=local(1, 1, 1), collisionMask=31, localOnly=True)  # fmt: skip
    p = build([e])
    assert set(p["objects"][0]["overte"]) == {"collisionMask", "localOnly", "registrationPoint"}
    notes = " ".join(p["notes"])
    assert "portalExitID" in notes and "private" in notes and "secret" not in json.dumps(p)


def test_own_depot_files_become_portable():
    own = "http://127.0.0.1:11110"
    e = ent("m", type="Model", modelURL=f"{own}/models/chair%202.glb", script=f"{own}/api/overte/scripts/spin.js/raw?v=3",
            serverScripts="https://s.example/x.js", compoundShapeURL="http://localhost:11110/models/hull.obj")  # fmt: skip
    p = build([e], origin=own)
    [o] = p["objects"]
    assert o["url"] == "depot:models/chair 2.glb" and o["script"] == "depot:scripts/spin.js"
    assert o["server_script"] == "https://s.example/x.js"
    assert o["overte"]["compoundShapeURL"] == "depot:models/hull.obj"
    assert p["scripts"] == ["depot:scripts/spin.js", "https://s.example/x.js"]
    assert not p["notes"]


def test_addresses_that_only_work_here_are_named():
    e = ent(
        "m",
        type="Model",
        modelURL="http://127.0.0.1:11110/models/house/a.glb",
        textures='{"a":"atp:/t.png"}',
    )
    notes = " ".join(build([e], origin="http://127.0.0.1:11110")["notes"])
    assert "http://127.0.0.1:11110/models/house/a.glb" in notes and "atp:" in notes


@pytest.mark.parametrize(
    ("e", "why"),
    [
        (ent("a", type="Model", modelURL=""), "address"), (ent("a", type="Web"), "address"),
        (ent("a", type="Model", modelURL="qrc:/x.glb"), "address"),
        (ent("a", entityHostType="avatar"), "avatar"), (ent("a", entityHostType="local"), "one client"),
        (ent("a", position=None), "position"), (ent("a", dimensions=local(1, None, 1)), "size"),
    ],
)  # fmt: skip
def test_what_cannot_be_saved_is_listed_with_the_reason(e, why):
    p = build([e, ent("ok"), ent("kid", x=1, parent="a")])
    assert {o["id"] for o in p["objects"]} == {"ok", "kid"}
    assert [x["id"] for x in p["left_out"]] == ["a"] and why in p["left_out"][0]["reason"]


def test_inline_scripts_are_reported_not_saved():
    p = build([ent("a", script="(function(){ this.preload = 1; })")])
    assert "script" not in p["objects"][0] and "script" in " ".join(p["notes"])


def test_ids_are_unique_and_the_file_is_valid():
    names = ["Chair", "Chair", "", "椅子", "CON", "x" * 90, "x" * 90]
    p = build([ent(f"e{i}", x=i, name=n) for i, n in enumerate(names)])
    ids = [o["id"] for o in p["objects"]]
    assert ids[:5] == ["chair", "chair-2", "box", "box-2", "box-con"] and len(set(ids)) == 7
    doc = {"format": "xr-project", "format_version": 1, "id": "t", "name": "T", "revision": 1,
           "bounds": p["bounds"], "objects": p["objects"]}  # fmt: skip
    parse(json.dumps(doc), "projects", "t")


# -- route ------------------------------------------------------------------------------------


@pytest.fixture
def world(monkeypatch, tmp_path):
    """A bridge that answers from a list of entities."""
    monkeypatch.setenv("XR_LIBRARY_DIR", str(tmp_path))
    state = {"entities": [ent("a"), ent("b", x=2)], "settled": True, "unknown": False, "calls": []}

    async def send(action, payload, timeout=5.0):
        state["calls"].append((action, payload))
        if action == "find_nearby":
            return {"status": "success", "items": state["entities"], "settled": state["settled"]}
        if state["unknown"]:
            return {"status": "error", "code": "unknown_action", "message": "Unknown action"}
        by = {e["id"]: e for e in state["entities"]}
        gone = state.get("gone", [])
        return {
            "status": "success",
            "entities": [by[i] for i in payload["ids"] if i not in gone],
            "missing": gone,
            "can_view_urls": True,
        }

    monkeypatch.setattr(project_save.hub, "send", send)
    monkeypatch.setattr(project_save.hub, "connected", lambda: state.get("up", True))
    return state


def post(**kw):
    area = {"min": [-5, -5], "max": [5, 5], "y_min": -1, "y_max": 10}
    return TestClient(app).post(URL, json={"area": area, **kw})


def test_dry_run_writes_nothing(world):
    r = post(dry_run=True).json()
    assert [m["name"] for m in r["members"]] == ["a", "b"] and r["bounds"] == [3, 1, 1]
    assert Library().list("projects")[0] == []


def test_save_then_save_again_with_the_revision(world):
    r = post(id="den", name="Den", tags=["x"])
    assert r.status_code == 200 and r.json()["item"]["revision"] == 1
    assert "objects" not in r.json()["item"] and r.json()["item"]["object_count"] == 2
    assert post(id="den", name="Den").status_code == 409
    world["entities"].append(ent("c", z=1))
    r = post(id="den", revision=1).json()["item"]
    assert (r["revision"], r["object_count"], r["name"], r["tags"]) == (2, 3, "Den", ["x"])


def test_big_selections_are_read_in_pages(world):
    world["entities"] = [ent(f"e{i}") for i in range(60)]
    assert post(id="many", name="Many").json()["item"]["object_count"] == 60
    assert [len(p["ids"]) for a, p in world["calls"] if a == "read_entities"] == [25, 25, 10]


@pytest.mark.parametrize(
    ("change", "body", "status", "text"),
    [
        ({"up": False}, {}, 503, "bridge"),
        ({"entities": []}, {}, 422, "Nothing"),
        ({"entities": [ent(f"e{i}") for i in range(201)]}, {}, 422, "201"),
        ({"settled": False}, {}, 503, "still loading"),
        ({"unknown": True}, {}, 409, "restart"),
        ({}, {"area": {"min": [5, 5], "max": [0, 0], "y_min": 0, "y_max": 1}}, 422, "min"),
        ({}, {"area": {"min": [-900, 0], "max": [900, 1], "y_min": 0, "y_max": 1}}, 422, "too large"),
        ({}, {"id": None}, 422, "id"),
    ],
)  # fmt: skip
def test_refusals_say_why_and_write_nothing(world, change, body, status, text):
    world.update(change)
    r = post(**{"id": "den", "name": "Den", **body})
    assert r.status_code == status and text in json.dumps(r.json()["detail"])
    assert Library().list("projects")[0] == []


def test_an_object_that_vanishes_while_reading_is_reported(world):
    world["gone"] = ["b"]
    r = post(id="den", name="Den").json()
    assert r["item"]["object_count"] == 1 and r["left_out"][0]["id"] == "b"


@pytest.fixture
def through_app(world, monkeypatch):
    """MCP tools talk to this app instead of a running backend."""
    real = httpx.AsyncClient
    monkeypatch.setattr(
        tools_world.httpx,
        "AsyncClient",
        lambda **kw: real(transport=httpx.ASGITransport(app=app), **kw),
    )
    return world


async def test_tool_looks_saves_and_edits_details(through_app):
    spot = {"area_min": [-5, -5], "area_max": [5, 5]}
    r = await server.overte_project_save(**spot, dry_run=True)
    assert r["success"] and len(r["data"]["members"]) == 2, r
    r = await server.overte_project_save("den", name="Den", exclude=["b"], **spot)
    assert r["success"] and r["data"]["item"]["object_count"] == 1, r
    through_app["up"] = False  # details need no Overte
    r = await server.overte_project_save("den", notes="cosy", revision=1)
    assert r["data"]["item"]["notes"] == "cosy" and r["data"]["item"]["object_count"] == 1, r
    r = await server.overte_project_save("den", name="x")
    assert not r["success"] and "area" in json.dumps(r)
    r = await server.overte_project_save("two", name="Two", area_min=[0, 0])
    assert not r["success"]


def test_details_route_does_not_touch_objects(world):
    post(id="den", name="Den")
    c, url = TestClient(app), "/api/overte/library/projects/den"
    assert c.put(url, json={"revision": 1, "objects": []}).status_code == 422
    assert c.put(url, json={"revision": 7, "name": "X"}).status_code == 409
    r = c.put(url, json={"revision": 1, "name": "Snug", "description": None})
    assert r.json()["item"]["name"] == "Snug" and r.json()["item"]["object_count"] == 2
