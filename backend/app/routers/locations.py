from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import Text, cast, func, select, update
from sqlalchemy.sql.expression import CTE
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import aliased

from ..deps import DB, CurrentUser
from ..models import Category, Item, Location, Tag
from ..schemas import (
    CategoryIn,
    CategoryOut,
    CategoryPatch,
    LocationIn,
    LocationOut,
    LocationPatch,
    TagIn,
    TagOut,
    TagPatch,
)

router = APIRouter(prefix="/api", tags=["locations", "categories", "tags"])


def subtree_cte(location_id: int) -> CTE:
    """Recursive CTE with column `id`: location_id and every folder below it."""
    tree = select(Location.id).where(Location.id == location_id).cte("subtree", recursive=True)
    child = aliased(Location)
    return tree.union_all(select(child.id).where(child.parent_id == tree.c.id))


def named_subtrees_cte(like: str) -> CTE:
    """Recursive CTE with column `id`: every folder whose name matches the
    (escaped) LIKE pattern, plus everything below those folders."""
    # UNION, not UNION ALL: nested matches would otherwise repeat.
    tree = select(Location.id).where(Location.name.ilike(like, escape="\\")).cte(recursive=True)
    child = aliased(Location)
    return tree.union(select(child.id).where(child.parent_id == tree.c.id))


async def _sibling_name_taken(db: DB, name: str, parent_id: int | None, skip_id: int | None) -> bool:
    stmt = select(Location.id).where(
        func.lower(Location.name) == name.strip().lower(),
        Location.parent_id.is_(None) if parent_id is None else Location.parent_id == parent_id,
    )
    if skip_id is not None:
        stmt = stmt.where(Location.id != skip_id)
    return (await db.scalar(stmt.limit(1))) is not None


# --- locations ---
@router.get("/locations", response_model=list[LocationOut])
async def list_locations(db: DB, _: CurrentUser) -> list[Location]:
    return list(await db.scalars(select(Location).order_by(Location.name)))


class LocationCount(BaseModel):
    location_id: int | None  # None = items with no location
    count: int


@router.get("/locations/counts", response_model=list[LocationCount])
async def location_counts(db: DB, _: CurrentUser) -> list[LocationCount]:
    """Items directly in each folder; the UI adds them up for sub-folders."""
    rows = await db.execute(select(Item.location_id, func.count()).group_by(Item.location_id))
    return [LocationCount(location_id=lid, count=n) for lid, n in rows]


@router.patch("/locations/{location_id}", response_model=LocationOut)
async def update_location(location_id: int, body: LocationPatch, db: DB, _: CurrentUser) -> Location:
    """Rename, re-describe or move (parent_id) a folder."""
    loc = await db.get(Location, location_id)
    if loc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    data = body.model_dump(exclude_unset=True)
    if "parent_id" in data and data["parent_id"] is not None:
        tree = subtree_cte(location_id)
        if await db.scalar(select(tree.c.id).where(tree.c.id == data["parent_id"])):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Can't move a folder into itself")
    name = data.get("name", loc.name)
    parent_id = data.get("parent_id", loc.parent_id)
    if await _sibling_name_taken(db, name, parent_id, location_id):
        raise HTTPException(status.HTTP_409_CONFLICT, f'There is already a "{name}" there')
    for field, value in data.items():
        setattr(loc, field, value)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Parent location does not exist")
    await db.refresh(loc)
    return loc


@router.post("/locations", response_model=LocationOut, status_code=status.HTTP_201_CREATED)
async def create_location(body: LocationIn, db: DB, _: CurrentUser) -> Location:
    if await _sibling_name_taken(db, body.name, body.parent_id, None):
        raise HTTPException(status.HTTP_409_CONFLICT, f'There is already a "{body.name}" there')
    loc = Location(**body.model_dump())
    db.add(loc)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Parent location does not exist")
    return loc


@router.delete("/locations/{location_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_location(location_id: int, db: DB, _: CurrentUser) -> None:
    loc = await db.get(Location, location_id)
    if loc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    # Refuse rather than silently un-assigning items.
    n = await db.scalar(select(func.count()).select_from(Item).where(Item.location_id == location_id))
    if n:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"Folder still holds {n} item{'s' if n != 1 else ''}; move them first"
        )
    await db.delete(loc)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Folder still has sub-folders; delete or move them first")


# --- tags ---
@router.get("/tags", response_model=list[TagOut])
async def list_tags(db: DB, _: CurrentUser) -> list[Tag]:
    return list(await db.scalars(select(Tag).order_by(Tag.name)))


@router.post("/tags", response_model=TagOut, status_code=status.HTTP_201_CREATED)
async def create_tag(body: TagIn, db: DB, _: CurrentUser) -> Tag:
    tag = Tag(**body.model_dump())
    db.add(tag)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Tag already exists")
    await db.refresh(tag)
    return tag


@router.patch("/tags/{tag_id}", response_model=TagOut)
async def update_tag(tag_id: int, body: TagPatch, db: DB, _: CurrentUser) -> Tag:
    tag = await db.get(Tag, tag_id)
    if tag is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(tag, field, value)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Tag already exists")
    await db.refresh(tag)
    return tag


@router.delete("/tags/{tag_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_tag(tag_id: int, db: DB, _: CurrentUser) -> None:
    """Removes the tag from every item; the items themselves stay."""
    tag = await db.get(Tag, tag_id)
    if tag is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    await db.delete(tag)
    await db.commit()


# --- categories ---
@router.get("/categories", response_model=list[CategoryOut])
async def list_categories(db: DB, _: CurrentUser) -> list[Category]:
    return list(await db.scalars(select(Category).order_by(Category.name)))


@router.post("/categories", response_model=CategoryOut, status_code=status.HTTP_201_CREATED)
async def create_category(body: CategoryIn, db: DB, _: CurrentUser) -> Category:
    cat = Category(**body.model_dump(exclude_none=True))
    db.add(cat)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Category already exists")
    return cat


@router.patch("/categories/{category_id}", response_model=CategoryOut)
async def update_category(category_id: int, body: CategoryPatch, db: DB, _: CurrentUser) -> Category:
    """Rename a category or replace its fields. Removing a field leaves the
    values items already have; renaming one (renames) moves them."""
    cat = await db.get(Category, category_id)
    if cat is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    if body.name is not None:
        cat.name = body.name
    if body.attribute_schema is not None:
        old_keys = set(cat.attribute_schema)
        for old, new in body.renames.items():
            if old not in old_keys or new in old_keys or new not in body.attribute_schema:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, f'Can\'t rename field "{old}" to "{new}"')
            await db.execute(
                update(Item)
                .where(
                    Item.category_id == category_id,
                    Item.attributes.has_key(old),
                    ~Item.attributes.has_key(new),
                )
                .values(
                    attributes=(Item.attributes - old).concat(
                        func.jsonb_build_object(cast(new, Text), Item.attributes[old])
                    ),
                    updated_at=Item.updated_at,  # not an edit to the item itself
                )
                .execution_options(synchronize_session=False)
            )
        cat.attribute_schema = {
            k: f.model_dump(exclude_none=True) for k, f in body.attribute_schema.items()
        }
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Category already exists")
    await db.refresh(cat)
    return cat


@router.delete("/categories/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_category(category_id: int, db: DB, _: CurrentUser) -> None:
    cat = await db.get(Category, category_id)
    if cat is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    await db.delete(cat)
    await db.commit()
