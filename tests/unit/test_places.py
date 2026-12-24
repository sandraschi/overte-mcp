"""Live places directory: filtering, ordering and distrust of its text."""

import httpx
import pytest
from fastapi.testclient import TestClient

from overte_mcp import places
from overte_mcp.http_server import app


def raw(
    name,
    *,
    users=0,
    rating="everyone",
    desc="Nice",
    proto="A",
    address="1.2.3.4:40102/0,0,0/0,0,0,1",
):
    return {
        "name": name, "address": address, "description": desc, "maturity": rating,
        "current_attendance": 0, "thumbnail": "https://tracker.example/x.png",
        "domain": {"num_users": users, "capacity": 10, "protocol_version": proto, "version": "2026.10.1"},
    }  # fmt: skip


@pytest.fixture
def directory(monkeypatch):
    """Serve canned directory replies through a real httpx client."""
    state = {"places": [], "calls": 0, "reply": None}

    def handle(request):
        state["calls"] += 1
        return state["reply"] or httpx.Response(
            200, json={"status": "success", "data": {"places": state["places"]}}
        )

    monkeypatch.setattr(places, "_transport", httpx.MockTransport(handle))
    places.clear_cache()
    yield state
    places.clear_cache()


def browse(**params):
    return TestClient(app).get("/api/overte/places", params=params)


def names(r):
    return [p["name"] for p in r.json()["places"]]


def test_busy_places_first_then_described_then_by_name(directory):
    directory["places"] = [
        raw("zeta"), raw("dull", desc="A place in dull"), raw("Alpha"), raw("busy", users=3, desc=""),
    ]  # fmt: skip
    r = browse()
    assert names(r) == ["busy", "Alpha", "zeta", "dull"]
    assert r.json()["places"][0]["people"] == 3
    assert r.json()["places"][3]["description"] == ""


def test_rating_filter_counts_what_it_hides(directory):
    directory["places"] = [
        raw("a"), raw("b", rating="teen"), raw("c", rating="mature"), raw("d", rating="unrated"),
        raw("e", rating="something-new"),
    ]  # fmt: skip
    assert (names(browse()), browse().json()["hidden_by_rating"]) == (["a"], 4)
    assert names(browse(rating="teen")) == ["a", "b"]
    assert len(names(browse(rating="all"))) == 5
    assert browse(rating="nonsense").status_code == 422


def test_address_becomes_a_link_or_none(directory):
    directory["places"] = [raw("a"), raw("b", address='x" onclick="y'), raw("c", address=None)]
    assert [p["address"] for p in browse().json()["places"]] == [
        "hifi://1.2.3.4:40102/0,0,0/0,0,0,1", None, None,
    ]  # fmt: skip


def test_odd_version_is_marked(directory):
    directory["places"] = [raw("a"), raw("b"), raw("c", proto="B")]
    assert [p["common_protocol"] for p in browse().json()["places"]] == [True, True, False]


def test_malformed_entries_do_not_break_the_list(directory):
    directory["places"] = [
        raw("a"),
        None,
        {"name": 5},
        {"name": "bare"},
        raw("t", desc="x\u0000\n\u202ey" + "z" * 5000),
    ]
    r = browse(rating="all")
    assert names(r) == ["a", "t", "bare"]
    text = r.json()["places"][1]["description"]
    assert text.startswith("x y") and len(text) <= 500


def test_thumbnails_are_not_passed_on(directory):
    """Loading them would show the user's IP address to servers run by strangers."""
    directory["places"] = [raw("a")]
    assert "tracker.example" not in browse().text


def test_fetched_once_a_minute(directory):
    directory["places"] = [raw("a")]
    browse(), browse(rating="all")
    assert directory["calls"] == 1


@pytest.mark.parametrize(
    "reply",
    [httpx.Response(500), httpx.Response(200, text="<html>"), httpx.Response(200, json={"data": []}),
     httpx.Response(200, json={"status": "fail"})],
)  # fmt: skip
def test_directory_trouble_is_a_502_not_an_empty_list(directory, reply):
    directory["reply"] = reply
    r = browse()
    assert r.status_code == 502 and "directory" in r.json()["detail"]
