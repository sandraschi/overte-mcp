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
