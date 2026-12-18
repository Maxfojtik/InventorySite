from fastapi import APIRouter, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from starlette.concurrency import run_in_threadpool

from .. import media
from ..config import get_settings
from ..deps import DB, CurrentUser
from ..models import Item, ItemImage
from ..schemas import ImageOut

router = APIRouter(prefix="/api", tags=["images"])

# Image ids never change content, so the browser may keep them. "private" keeps
# shared caches (NPM, Cloudflare) from storing a logged-in user's pictures.
CACHE_HEADERS = {"Cache-Control": "private, max-age=31536000, immutable"}


@router.post(
    "/items/{item_id}/images", response_model=ImageOut, status_code=status.HTTP_201_CREATED
)
async def upload_image(item_id: int, file: UploadFile, db: DB, _: CurrentUser) -> ItemImage:
    settings = get_settings()
    if await db.get(Item, item_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    count = await db.scalar(
        select(func.count()).select_from(ItemImage).where(ItemImage.item_id == item_id)
    )
    if count >= settings.max_images_per_item:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"An item can have at most {settings.max_images_per_item} pictures",
        )

    limit = settings.max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(
            status.HTTP_413_CONTENT_TOO_LARGE,
            f"Picture is larger than {settings.max_upload_mb} MB",
        )

    try:
        processed = await run_in_threadpool(media.process, data)
    except media.BadImage as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    del data

    key = media.new_key()
    await run_in_threadpool(media.save_files, key, processed)
    image = ItemImage(
        item_id=item_id,
        key=key,
        width=processed.width,
        height=processed.height,
        byte_size=len(processed.full),
    )
    db.add(image)
    try:
        await db.commit()
    except Exception:
        await db.rollback()
        await run_in_threadpool(media.delete_files, key)
        raise
    return image


async def _get_image(db: DB, image_id: int) -> ItemImage:
    image = await db.get(ItemImage, image_id)
    if image is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return image


def _file_response(path) -> FileResponse:
    if not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return FileResponse(path, media_type="image/webp", headers=CACHE_HEADERS)


@router.get("/images/{image_id}")
async def get_image(image_id: int, db: DB, _: CurrentUser) -> FileResponse:
    image = await _get_image(db, image_id)
    return _file_response(media.full_path(image.key))


@router.get("/images/{image_id}/thumb")
async def get_thumb(image_id: int, db: DB, _: CurrentUser) -> FileResponse:
    image = await _get_image(db, image_id)
    return _file_response(media.thumb_path(image.key))


@router.delete("/images/{image_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_image(image_id: int, db: DB, _: CurrentUser) -> None:
    image = await _get_image(db, image_id)
    key = image.key
    await db.delete(image)
    await db.commit()
    await run_in_threadpool(media.delete_files, key)
