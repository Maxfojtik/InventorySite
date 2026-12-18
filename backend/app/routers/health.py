from fastapi import APIRouter
from sqlalchemy import text

from ..deps import DB

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
async def health(db: DB) -> dict[str, str]:
    await db.execute(text("SELECT 1"))
    return {"status": "ok"}
