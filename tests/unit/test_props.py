"""Tests for the prop catalogue loader."""

import json
from typing import get_args

from overte_mcp.props import Prop, load_catalogue

GOOD = {
    "id": "good-prop",
    "name": "Good",
    "category": "utility",
    "description": "ok",
    "parts": [{"type": "Box", "dimensions": [1, 1, 1]}],
}


def _write(tmp_path, entries):
    path = tmp_path / "catalogue.json"
    path.write_text(json.dumps({"version": 1, "props": entries}))
    return path


def test_shipped_catalogue_is_valid():
    props, errors = load_catalogue()
    assert errors == []
    assert len(props) >= 25
    ids = [p.id for p in props]
    assert len(ids) == len(set(ids))
    categories = set(get_args(Prop.model_fields["category"].annotation))
    assert {p.category for p in props} == categories
    assert not {"box", "cup", "ball", "table", "chair"} & set(ids)


def test_bad_entry_reported_others_kept(tmp_path):
    entries = [
        GOOD,
        {**GOOD, "id": "bad-type", "parts": [{"type": "Teapot", "dimensions": [1, 1, 1]}]},
        {**GOOD, "id": "bad-dims", "parts": [{"type": "Box", "dimensions": [1, 2]}]},
        {
            **GOOD,
            "id": "bad-script",
            "parts": [{"type": "Box", "dimensions": [1, 1, 1], "script": "nope.js"}],
        },
    ]
    props, errors = load_catalogue(_write(tmp_path, entries))
    assert [p.id for p in props] == ["good-prop"]
    assert len(errors) == 3
    for pid in ("bad-type", "bad-dims", "bad-script"):
        assert sum(e.startswith(pid) for e in errors) == 1


def test_duplicate_id(tmp_path):
    entries = [{**GOOD, "id": "a"}, {**GOOD, "id": "a"}]
    props, errors = load_catalogue(_write(tmp_path, entries))
    assert len(props) == 1
    assert len(errors) == 1 and "duplicate" in errors[0]


def test_unknown_field_and_reserved_property_rejected(tmp_path):
    entries = [
        GOOD,
        {
            **GOOD,
            "id": "typo",
            "parts": [{"type": "Box", "dimensions": [1, 1, 1], "server_scrpt": "x"}],
        },
        {**GOOD, "id": "typo-top", "colour": "red"},
        {
            **GOOD,
            "id": "reserved",
            "parts": [
                {
                    "type": "Box",
                    "dimensions": [1, 1, 1],
                    "properties": {"position": {}, "name": "ok"},
                }
            ],
        },
    ]
    props, errors = load_catalogue(_write(tmp_path, entries))
    assert [p.id for p in props] == ["good-prop"]
    assert len(errors) == 3
    assert any(e.startswith("reserved") and "reserved" in e for e in errors)


def test_part_rotation_fields_default_zero():
    from overte_mcp.props import PropPart

    p = PropPart(type="Box", dimensions=[1, 1, 1], pitch=90)
    assert (p.yaw, p.pitch, p.roll) == (0.0, 90.0, 0.0)


def test_text_part_color_rejected(tmp_path):
    entries = [
        GOOD,
        {
            **GOOD,
            "id": "bad-text",
            "parts": [{"type": "Text", "dimensions": [1, 1, 0.01], "color": [1, 1, 1]}],
        },
        {
            **GOOD,
            "id": "ok-text",
            "parts": [
                {
                    "type": "Text",
                    "dimensions": [1, 1, 0.01],
                    "properties": {"backgroundColor": {"red": 1, "green": 2, "blue": 3}},
                }
            ],
        },
    ]
    props, errors = load_catalogue(_write(tmp_path, entries))
    assert [p.id for p in props] == ["good-prop", "ok-text"]
    assert len(errors) == 1 and "backgroundColor" in errors[0] and errors[0].startswith("bad-text")
