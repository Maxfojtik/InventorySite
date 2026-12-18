from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool

from .. import media
from ..deps import DB, CurrentUser
from ..models import Item
from ..schemas import ItemIn, ItemOut, ItemPatch

router = APIRouter(prefix="/api/items", tags=["items"])

# Item.id breaks ties so paging is stable.
SORTS = {
    "name": (Item.name, Item.id),
    "newest": (Item.created_at.desc(), Item.id.desc()),
    "oldest": (Item.created_at, Item.id),
    "updated": (Item.updated_at.desc(), Item.id.desc()),
    "qty_low": (Item.quantity, Item.name),
    "qty_high": (Item.quantity.desc(), Item.name),
}


async def _commit_or_400(db: DB) -> None:
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unknown category_id or location_id")


@router.get("", response_model=list[ItemOut])
async def list_items(
    db: DB,
    _: CurrentUser,
    q: Annotated[str | None, Query(max_length=100)] = None,
    location_id: int | None = None,
    category_id: int | None = None,
    sort: Literal["name", "newest", "oldest", "updated", "qty_low", "qty_high"] = "name",
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[Item]:
    stmt = select(Item).order_by(*SORTS[sort]).limit(limit).offset(offset)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(Item.name.ilike(like), Item.description.ilike(like)))
    if location_id is not None:
        stmt = stmt.where(Item.location_id == location_id)
    if category_id is not None:
        stmt = stmt.where(Item.category_id == category_id)
    return list(await db.scalars(stmt))


@router.get("/{item_id}", response_model=ItemOut)
async def get_item(item_id: int, db: DB, _: CurrentUser) -> Item:
    item = await db.get(Item, item_id)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return item


@router.post("", response_model=ItemOut, status_code=status.HTTP_201_CREATED)
async def create_item(body: ItemIn, db: DB, _: CurrentUser) -> Item:
    item = Item(**body.model_dump())
    db.add(item)
    await _commit_or_400(db)
    await db.refresh(item, ["category", "location", "images", "created_at", "updated_at"])
    return item


@router.patch("/{item_id}", response_model=ItemOut)
async def update_item(item_id: int, body: ItemPatch, db: DB, _: CurrentUser) -> Item:
    item = await db.get(Item, item_id)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(item, field, value)
    await _commit_or_400(db)
    await db.refresh(item, ["category", "location", "updated_at"])
    return item


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_item(item_id: int, db: DB, _: CurrentUser) -> None:
    item = await db.get(Item, item_id)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    keys = [img.key for img in item.images]
    await db.delete(item)
    await db.commit()
    await run_in_threadpool(media.delete_files, *keys)
