from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import nulls_last, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from ..deps import DB, CurrentUser
from ..models import Checkout, Item
from ..schemas import CheckinIn, CheckoutWithItemOut

router = APIRouter(prefix="/api/checkouts", tags=["checkouts"])


def _with_item():
    # open_checkouts leads back to Checkout, and SQLAlchemy stops eager loading at
    # that cycle unless it is asked for by name.
    return selectinload(Checkout.item).selectinload(Item.open_checkouts)


@router.get("", response_model=list[CheckoutWithItemOut])
async def list_checkouts(
    db: DB,
    user: CurrentUser,
    # True: only what is out now (soonest due first). False: only returned ones.
    open: bool | None = True,
    mine: bool = False,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
) -> list[Checkout]:
    stmt = select(Checkout).options(_with_item()).limit(limit)
    if open is True:
        stmt = stmt.where(Checkout.checked_in_at.is_(None)).order_by(
            nulls_last(Checkout.due_at.asc()), Checkout.checked_out_at
        )
    else:
        if open is False:
            stmt = stmt.where(Checkout.checked_in_at.is_not(None))
        stmt = stmt.order_by(Checkout.checked_out_at.desc(), Checkout.id.desc())
    if mine:
        stmt = stmt.where(Checkout.user_id == user.id)
    return list(await db.scalars(stmt))


@router.post("/{checkout_id}/checkin", response_model=CheckoutWithItemOut)
async def checkin(checkout_id: int, body: CheckinIn, db: DB, user: CurrentUser) -> Checkout:
    co = await db.scalar(
        select(Checkout).where(Checkout.id == checkout_id).with_for_update(of=Checkout)
    )
    if co is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    if co.checked_in_at is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Already checked in")
    co.checked_in_at = datetime.now(UTC)
    co.checked_in_by_id = user.id
    if body.location_id is not None:
        item = await db.get(Item, co.item_id)
        if item is not None:
            item.location_id = body.location_id
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unknown location_id")
    db.expunge_all()  # reload the item so its open check-outs no longer list this one
    return await db.scalar(select(Checkout).where(Checkout.id == checkout_id).options(_with_item()))
