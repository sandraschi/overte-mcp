"""REST routes for saved projects and locations, and for the live places directory.

Plain `def` handlers where files are touched: FastAPI runs those in a thread.
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from . import places
from .library import Library, LibraryError

router = APIRouter()
Section = Literal["projects", "locations"]
_STATUS = {
    "not_found": 404,
    "conflict": 409,
    "read_only": 409,
    "write_failed": 500,
    "unreadable": 500,
}


class LocationSaveInput(BaseModel):
    fields: dict[str, Any] = Field(description="Fields to set; null removes an optional one.")
    revision: int | None = Field(None, description="Revision being changed; omit to create.")


def http_error(e: LibraryError) -> HTTPException:
    return HTTPException(status_code=_STATUS.get(e.code, 422), detail=str(e))


def project_summary(item: dict[str, Any]) -> dict[str, Any]:
    """A project with its object count instead of its objects; other items unchanged."""
    if "objects" not in item:
        return item
    rest = {k: v for k, v in item.items() if k != "objects"}
    return {**rest, "object_count": len(item["objects"])}


def _section(name: str) -> Section:
    if name == "projects":
        return "projects"
    if name == "locations":
        return "locations"
    raise HTTPException(status_code=404, detail="The library has 'projects' and 'locations'.")


@router.get("/api/overte/library/{section}")
def list_library(section: str) -> dict[str, Any]:
    """Saved and bundled items. A project is listed with its object count, not its objects."""
    lib = Library()
    items, errors = lib.list(_section(section))
    return {
        "status": "success",
        "items": [project_summary(i) for i in items],
        "errors": errors,
        "folder": str(lib.folder(section)),
    }


@router.get("/api/overte/library/{section}/{item_id}")
def get_library_item(section: str, item_id: str) -> dict[str, Any]:
    try:
        item, source = Library().get(_section(section), item_id)
    except LibraryError as e:
        raise http_error(e) from e
    return {"status": "success", "item": item, "source": source}


@router.put("/api/overte/library/locations/{item_id}")
def save_location(item_id: str, req: LocationSaveInput) -> dict[str, Any]:
    try:
        item = Library().save("locations", item_id, req.fields, req.revision)
    except LibraryError as e:
        raise http_error(e) from e
    return {"status": "success", "item": item, "message": f"Saved '{item['name']}'."}


class ProjectDetails(BaseModel):
    """What can be changed without reading the world again. Unset fields are left alone."""

    model_config = ConfigDict(extra="forbid")
    revision: int
    name: str | None = None
    description: str | None = None
    notes: str | None = None
    tags: list[str] | None = None


@router.put("/api/overte/library/projects/{item_id}")
def edit_project(item_id: str, req: ProjectDetails) -> dict[str, Any]:
    fields = req.model_dump(exclude_unset=True, exclude={"revision"})
    try:
        item = Library().save("projects", item_id, fields, req.revision)
    except LibraryError as e:
        raise http_error(e) from e
    summary = project_summary(item)
    return {"status": "success", "item": summary, "message": f"Saved '{item['name']}'."}


@router.delete("/api/overte/library/{section}/{item_id}")
def delete_library_item(section: str, item_id: str, confirm: bool = False) -> dict[str, Any]:
    if not confirm:
        raise HTTPException(status_code=400, detail="Deleting the file needs confirm=true.")
    try:
        Library().delete(_section(section), item_id)
    except LibraryError as e:
        raise http_error(e) from e
    return {"status": "success", "message": f"Deleted '{item_id}' from {section}."}


@router.get("/api/overte/places")
async def browse_places(rating: places.Rating = "everyone") -> dict[str, Any]:
    """Public places online now, from Overte's directory."""
    try:
        return {"status": "success", **await places.browse(rating)}
    except places.DirectoryError as e:
        raise HTTPException(status_code=502, detail=str(e)) from e
