"""Image decoding, re-encoding and file storage for item pictures.

Every upload is decoded with Pillow and re-encoded to WebP. That strips EXIF
(including GPS location), applies the EXIF rotation, caps the resolution, and
means the bytes we serve back are always ones we produced, never the
uploader's file.
"""

import os
import secrets
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from .config import get_settings

FULL_MAX_PX = 2048
THUMB_MAX_PX = 320
MAX_SOURCE_PIXELS = 60_000_000  # ~ 9000 x 6700; bigger is rejected before decoding
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP", "GIF", "BMP", "TIFF"}

# Pillow raises DecompressionBombError above 2x this; we check below it ourselves.
Image.MAX_IMAGE_PIXELS = MAX_SOURCE_PIXELS


class BadImage(ValueError):
    pass


@dataclass
class Processed:
    full: bytes
    thumb: bytes
    width: int
    height: int


def _encode(im: Image.Image, max_px: int, quality: int, icc: bytes | None) -> tuple[bytes, Image.Image]:
    out = im.copy()
    out.thumbnail((max_px, max_px), Image.Resampling.LANCZOS)
    buf = BytesIO()
    out.save(buf, "WEBP", quality=quality, method=4, exif=b"", icc_profile=icc or None)
    return buf.getvalue(), out


def _decode(data: bytes, draft_px: int) -> tuple[Image.Image, bytes | None]:
    """Validate and decode an upload. Returns the EXIF-rotated image and its ICC profile."""
    try:
        with Image.open(BytesIO(data)) as src:
            if src.format not in ALLOWED_FORMATS:
                raise BadImage(f"Unsupported image type ({src.format or 'unknown'})")
            w, h = src.size
            if w < 1 or h < 1 or w * h > MAX_SOURCE_PIXELS:
                raise BadImage("Image dimensions are too large")
            icc = src.info.get("icc_profile")
            # Let libjpeg decode at 1/2, 1/4 or 1/8 scale when that still
            # leaves at least 2x the output size. A 48 MP phone photo then
            # needs ~36 MB of RAM instead of ~150 MB. No-op for other formats.
            src.draft(None, (draft_px, draft_px))
            im = ImageOps.exif_transpose(src)  # loads pixel data; returns a copy
    except BadImage:
        raise
    except Image.DecompressionBombError:
        raise BadImage("Image dimensions are too large")
    except UnidentifiedImageError:
        raise BadImage("Not a supported image file")
    except (OSError, SyntaxError, ValueError, EOFError):
        raise BadImage("Image file is corrupt or truncated")
    return im, icc


def process(data: bytes) -> Processed:
    """Decode an uploaded image and produce the full-size and thumbnail WebPs.

    CPU-bound: call it from a worker thread.
    """
    im, icc = _decode(data, FULL_MAX_PX * 2)
    has_alpha = im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info)
    target = "RGBA" if has_alpha else "RGB"
    if im.mode != target:
        im = im.convert(target)

    full, full_im = _encode(im, FULL_MAX_PX, 85, icc)
    thumb, _ = _encode(im, THUMB_MAX_PX, 80, icc)
    return Processed(full=full, thumb=thumb, width=full_im.width, height=full_im.height)


VISION_MAX_PX = 1568  # Claude downsizes anything larger, so sending more only adds upload time


def for_vision(data: bytes) -> bytes:
    """Re-encode an upload as a JPEG sized for Claude's vision input.

    Nothing is stored. CPU-bound: call it from a worker thread.
    """
    im, _ = _decode(data, VISION_MAX_PX * 2)
    im = im.convert("RGB")
    im.thumbnail((VISION_MAX_PX, VISION_MAX_PX), Image.Resampling.LANCZOS)
    buf = BytesIO()
    im.save(buf, "JPEG", quality=85)
    return buf.getvalue()


def new_key() -> str:
    return secrets.token_hex(16)


def _media_dir() -> Path:
    return get_settings().media_dir


def full_path(key: str) -> Path:
    return _media_dir() / f"{key}.webp"


def thumb_path(key: str) -> Path:
    return _media_dir() / f"{key}_thumb.webp"


def _write_atomic(path: Path, data: bytes) -> None:
    tmp = path.with_name(f".{path.name}.tmp")
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def save_files(key: str, p: Processed) -> None:
    _media_dir().mkdir(parents=True, exist_ok=True)
    _write_atomic(full_path(key), p.full)
    _write_atomic(thumb_path(key), p.thumb)


def delete_files(*keys: str) -> None:
    for key in keys:
        full_path(key).unlink(missing_ok=True)
        thumb_path(key).unlink(missing_ok=True)
