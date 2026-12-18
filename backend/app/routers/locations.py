from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from ..deps import DB, CurrentUser
from ..models import Category, Location
from ..schemas import CategoryIn, CategoryOut, LocationIn, LocationOut

router = APIRouter(prefix="/api", tags=["locations", "categories"])


# --- locations ---
@router.get("/locations", response_model=list[LocationOut])
async def list_locations(db: DB, _: CurrentUser) -> list[Location]:
    return list(await db.scalars(select(Location).order_by(Location.name)))


@router.post("/locations", response_model=LocationOut, status_code=status.HTTP_201_CREATED)
async def create_location(body: LocationIn, db: DB, _: CurrentUser) -> Location:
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
    await db.delete(loc)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Location has child locations")


# --- categories ---
@router.get("/categories", response_model=list[CategoryOut])
async def list_categories(db: DB, _: CurrentUser) -> list[Category]:
    return list(await db.scalars(select(Category).order_by(Category.name)))


@router.post("/categories", response_model=CategoryOut, status_code=status.HTTP_201_CREATED)
async def create_category(body: CategoryIn, db: DB, _: CurrentUser) -> Category:
    cat = Category(**body.model_dump())
    db.add(cat)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Category already exists")
    return cat


@router.delete("/categories/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_category(category_id: int, db: DB, _: CurrentUser) -> None:
    cat = await db.get(Category, category_id)
    if cat is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    await db.delete(cat)
    await db.commit()
