from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import exists, or_, select
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool

from .. import media
from ..deps import DB, CurrentUser
from ..models import Checkout, Item, Tag
from ..schemas import CheckoutIn, CheckoutOut, ItemIn, ItemOut, ItemPatch
from .locations import subtree_cte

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


async def _load_tags(db: DB, tag_ids: list[int]) -> list[Tag]:
    ids = set(tag_ids)
    if not ids:
        return []
    tags = list(await db.scalars(select(Tag).where(Tag.id.in_(ids))))
    if len(tags) != len(ids):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unknown tag_id")
    return tags


@router.get("", response_model=list[ItemOut])
async def list_items(
    db: DB,
    _: CurrentUser,
    q: Annotated[str | None, Query(max_length=100)] = None,
    location_id: int | None = None,
    # Also match items in sub-folders of location_id.
    recursive: bool = False,
    # Only items with no location (location_id is then ignored).
    unassigned: bool = False,
    category_id: int | None = None,
    tag_id: int | None = None,
    checked_out: bool | None = None,
    sort: Literal["name", "newest", "oldest", "updated", "qty_low", "qty_high"] = "name",
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[Item]:
    stmt = select(Item).order_by(*SORTS[sort]).limit(limit).offset(offset)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(Item.name.ilike(like), Item.description.ilike(like)))
    if unassigned:
        stmt = stmt.where(Item.location_id.is_(None))
    elif location_id is not None:
        if recursive:
            tree = subtree_cte(location_id)
            stmt = stmt.where(Item.location_id.in_(select(tree.c.id)))
        else:
            stmt = stmt.where(Item.location_id == location_id)
    if category_id is not None:
        stmt = stmt.where(Item.category_id == category_id)
    if tag_id is not None:
        stmt = stmt.where(Item.tags.any(Tag.id == tag_id))
    if checked_out is not None:
        is_out = exists().where(Checkout.item_id == Item.id, Checkout.checked_in_at.is_(None))
        stmt = stmt.where(is_out if checked_out else ~is_out)
    return list(await db.scalars(stmt))


@router.get("/{item_id}", response_model=ItemOut)
async def get_item(item_id: int, db: DB, _: CurrentUser) -> Item:
    item = await db.get(Item, item_id)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return item


@router.post("", response_model=ItemOut, status_code=status.HTTP_201_CREATED)
async def create_item(body: ItemIn, db: DB, _: CurrentUser) -> Item:
    data = body.model_dump()
    tags = await _load_tags(db, data.pop("tag_ids"))
    item = Item(**data, tags=tags)
    db.add(item)
    await _commit_or_400(db)
    await db.refresh(
        item, ["category", "location", "images", "tags", "open_checkouts", "created_at", "updated_at"]
    )
    return item


@router.patch("/{item_id}", response_model=ItemOut)
async def update_item(item_id: int, body: ItemPatch, db: DB, _: CurrentUser) -> Item:
    item = await db.get(Item, item_id)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    data = body.model_dump(exclude_unset=True)
    if "tag_ids" in data:
        tag_ids = data.pop("tag_ids")
        item.tags = await _load_tags(db, tag_ids or [])
    for field, value in data.items():
        setattr(item, field, value)
    await _commit_or_400(db)
    await db.refresh(item, ["category", "location", "tags", "updated_at"])
    return item


# --- check-out / check-in ---
@router.post("/{item_id}/checkout", response_model=ItemOut)
async def checkout_item(item_id: int, body: CheckoutIn, db: DB, user: CurrentUser) -> Item:
    # Lock the row so two phones can't both take the last one.
    item = await db.scalar(select(Item).where(Item.id == item_id).with_for_update(of=Item))
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    if not any(t.checkoutable for t in item.tags):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This item has no check-out tag")
    available = item.quantity - sum(c.quantity for c in item.open_checkouts)
    if body.quantity > available:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Only {max(available, 0)} available")
    db.add(Checkout(item_id=item.id, user_id=user.id, **body.model_dump()))
    await db.commit()
    await db.refresh(item, ["open_checkouts", "updated_at"])
    return item


@router.get("/{item_id}/checkouts", response_model=list[CheckoutOut])
async def item_checkout_history(
    item_id: int,
    db: DB,
    _: CurrentUser,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[Checkout]:
    stmt = (
        select(Checkout)
        .where(Checkout.item_id == item_id)
        .order_by(Checkout.checked_out_at.desc(), Checkout.id.desc())
        .limit(limit)
    )
    return list(await db.scalars(stmt))


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_item(item_id: int, db: DB, _: CurrentUser) -> None:
    item = await db.get(Item, item_id)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    keys = [img.key for img in item.images]
    await db.delete(item)
    await db.commit()
    await run_in_threadpool(media.delete_files, *keys)
