"""Document checklist. Every route needs a login and only touches that user's items."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Path
from pydantic import BaseModel, ConfigDict, StringConstraints

from app import db
from app.auth import CurrentUser

router = APIRouter(prefix="/api/checklist", tags=["checklist"])

# The upper limit is the largest PostgreSQL BIGINT.
ItemId = Annotated[int, Path(ge=1, le=2**63 - 1)]
# One line of text, without control characters.
Title = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=200,
        pattern=r"^[^\x00-\x1f\x7f]+$",
    ),
]


class NewItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Title


class ItemUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    done: bool


class Item(BaseModel):
    id: int
    title: str
    source_url: str | None
    done: bool


def _not_found() -> HTTPException:
    # Same answer for a missing item and for one that belongs to someone else.
    return HTTPException(status_code=404, detail="Checklist item not found.")


@router.get("", summary="List my checklist")
def list_items(user: CurrentUser) -> list[Item]:
    return [Item(**row) for row in db.list_checklist(user.id)]


@router.post("", status_code=201, summary="Add an item")
def add_item(body: NewItem, user: CurrentUser) -> Item:
    return Item(**db.add_checklist_item(user.id, body.title))


@router.patch("/{item_id}", summary="Tick or untick an item")
def update_item(item_id: ItemId, body: ItemUpdate, user: CurrentUser) -> Item:
    row = db.set_checklist_item_done(user.id, item_id, body.done)
    if row is None:
        raise _not_found()
    return Item(**row)


@router.delete("/{item_id}", status_code=204, summary="Delete an item")
def delete_item(item_id: ItemId, user: CurrentUser) -> None:
    if not db.delete_checklist_item(user.id, item_id):
        raise _not_found()
