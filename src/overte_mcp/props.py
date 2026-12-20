"""Prop catalogue: multi-part ready-made objects, loaded and validated from JSON.

Torus convention (assumed, not verified live): the ring lies flat in local XZ, so
dimensions x/z are the ring diameter and y the tube thickness.
"""

import json
import logging
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .paths import shipped_dir

logger = logging.getLogger(__name__)

CATALOGUE_PATH = shipped_dir("props") / "catalogue.json"
_SCRIPTS_DIR = shipped_dir("scripts")

PART_TYPES: frozenset[str] = frozenset(
    {"Box", "Sphere", "Shape", "Light", "Text", "Web", "ParticleEffect", "Zone", "Model", "Image"}
)


RESERVED_PROPERTY_KEYS: frozenset[str] = frozenset(
    {"type", "position", "rotation", "dimensions", "parentID", "localPosition", "localRotation"}
)


Finite = Annotated[float, Field(allow_inf_nan=False)]
PositiveFinite = Annotated[float, Field(gt=0, allow_inf_nan=False)]


class PropPart(BaseModel):
    """One entity of a prop.

    Rotation (degrees) is composed as yaw (prop + part, about vertical Y), then pitch
    (about local X), then roll (about local Z). Raw `properties` are merged last and
    must not contain the reserved keys the spawner computes itself.
    """

    model_config = ConfigDict(extra="forbid")

    type: str
    offset: list[Finite] = Field(default_factory=lambda: [0.0, 0.0, 0.0])
    dimensions: list[PositiveFinite]
    yaw: Finite = 0.0
    pitch: Finite = 0.0
    roll: Finite = 0.0
    color: list[Finite] | None = None
    properties: dict[str, Any] = Field(default_factory=dict)
    script: str | None = None
    server_script: str | None = None

    @field_validator("type")
    @classmethod
    def _check_type(cls, v: str) -> str:
        if v not in PART_TYPES:
            raise ValueError(f"unknown part type {v!r}")
        return v

    @field_validator("offset", "dimensions", "color")
    @classmethod
    def _check_vec3(cls, v: list[float] | None) -> list[float] | None:
        if v is not None and len(v) != 3:
            raise ValueError(f"vector must have 3 numbers, got {len(v)}")
        return v

    @model_validator(mode="after")
    def _check_reserved_keys_and_color(self) -> "PropPart":
        reserved = sorted(RESERVED_PROPERTY_KEYS & self.properties.keys())
        if reserved:
            raise ValueError(f"properties may not set reserved keys {reserved}")
        if self.type == "Text" and self.color is not None:
            raise ValueError(
                "Text parts must not set 'color'; use properties.backgroundColor and "
                "properties.textColor (0-255 dicts)"
            )
        if self.color is not None and not all(0.0 <= c <= 1.0 for c in self.color):
            raise ValueError("color values must lie in [0, 1]")
        return self


class Prop(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")
    name: str
    category: Literal[
        "furniture", "lighting", "signage", "nature", "fx", "navigation", "showcase", "utility"
    ]
    description: str
    parts: list[PropPart] = Field(min_length=1)
    recolorable: bool = True


def load_catalogue(
    path: Path | None = None, scripts_dir: Path | None = None
) -> tuple[list[Prop], list[str]]:
    """Load the catalogue. Returns (valid_props, errors); one bad prop never hides the others."""
    path = path or CATALOGUE_PATH
    scripts_dir = scripts_dir or _SCRIPTS_DIR
    try:
        raw = json.loads(path.read_text())
        entries = raw["props"]
        if not isinstance(entries, list):
            raise TypeError("'props' must be a list")
    except (OSError, ValueError, KeyError, TypeError) as e:
        return [], [f"catalogue: cannot read {path}: {e}"]

    props: list[Prop] = []
    errors: list[str] = []
    seen: set[str] = set()
    for i, entry in enumerate(entries):
        raw_id = entry.get("id") if isinstance(entry, dict) else None
        label = raw_id if isinstance(raw_id, str) and raw_id else f"#{i}"
        try:
            prop = Prop.model_validate(entry)
        except ValueError as e:
            errors.append(f"{label}: {str(e).replace(chr(10), ' ')}")
            continue
        if prop.id in seen:
            errors.append(f"{prop.id}: duplicate id")
            continue
        missing = [
            s
            for part in prop.parts
            for s in (part.script, part.server_script)
            if s and not (scripts_dir / s).is_file()
        ]
        if missing:
            errors.append(f"{prop.id}: unknown script {missing[0]!r}")
            continue
        seen.add(prop.id)
        props.append(prop)
    for err in errors:
        logger.warning("prop catalogue: %s", err)
    return props, errors
