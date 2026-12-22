"""Intake: Claude looks at photos of a part and drafts the item record.

Nothing is saved here. The browser shows the draft in editable fields and
saves it through the normal /api/items endpoints. To keep the writing
consistent, every request includes the most recently edited items as style
examples, so corrections Max makes on save carry into later drafts.
"""

import json
import logging
import re
from base64 import standard_b64encode
from typing import Annotated, Any

import anthropic
from fastapi import APIRouter, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from .. import claude, media
from ..config import get_settings
from ..deps import DB, CurrentUser
from ..models import Category, Item, Tag

router = APIRouter(prefix="/api/intake", tags=["intake"])
log = logging.getLogger(__name__)

class AttributeOut(BaseModel):
    key: str
    value: str


class SuggestionOut(BaseModel):
    name: str
    description: str
    quantity: int
    category_id: int | None
    tag_ids: list[int]
    attributes: list[AttributeOut]
    uncertain: str  # shown to Max, not saved


class StatusOut(BaseModel):
    enabled: bool
    max_photos: int


@router.get("/status", response_model=StatusOut)
async def intake_status(db: DB, _: CurrentUser) -> StatusOut:
    cfg = await claude.load_config(db)
    return StatusOut(enabled=cfg.api_key is not None, max_photos=get_settings().intake_max_photos)


SYSTEM = """\
You catalog parts for a personal workshop inventory of tools and electronics \
components. You get photos of a single item and draft its inventory record. \
There are two kinds of photos:
- Item photos: the item itself (several are different views of the same \
thing). These are saved with the record.
- Extra photos (optional): context only, e.g. the whole pile or bag so you can \
count the units, or a label, package or datasheet. They are not saved.

Writing style matters most. The examples are real records the owner wrote or \
corrected. Match them closely: how names are built (word order, what goes \
first, capitalization, abbreviations, how values and units are written), how \
long descriptions are and their tone, and which attribute keys are used for \
each category. When an example in the same category exists, mirror its \
structure. If there are no examples, use a short, plain style: a name like \
"10k ohm 1/4W resistor" or "Bosch 1-1/4 in. bi-metal hole saw", and a \
one-sentence description.

Rules:
- name: what the item is, specific enough to tell it apart from similar items \
(brand, model, key value). No quantity in the name.
- category: one of the listed categories, or "" if none fits.
- tags: pick from the listed tags the way the examples use them, e.g. a tag \
that similar items carry. Leave out any tag you are not sure about; an empty \
list is fine.
- attributes: when the category has an attribute schema, use exactly those \
keys and write values in the units the schema gives, as plain numbers when the \
schema says number. When it says choice, use one of its options exactly as \
written, or leave the attribute out if none fits. Add other keys only when the examples do the same. Read \
values from labels, markings and color codes; do not invent specs you cannot \
see or reliably infer from a visible part number.
- quantity: count the identical units in the extra photos when there are \
any, otherwise in the item photos. Count carefully; if units overlap or are \
hidden, give your best count and say so in uncertain. If nothing can be \
counted, 1.
- description: describe the item itself: what it is, plus what's visible in \
the photo (type, size, material, condition, markings, part numbers). Do not \
say what it is used for or suggest uses or projects. Follow the examples' length.
- uncertain: one short line on anything you guessed or couldn't read, or "" \
if nothing.
"""


def _schema(category_names: list[str], tag_names: list[str]) -> dict[str, Any]:
    schema: dict[str, Any] = {
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "category": {"type": "string", "enum": [*category_names, ""]},
            "quantity": {"type": "integer"},
            "description": {"type": "string"},
            "attributes": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"key": {"type": "string"}, "value": {"type": "string"}},
                    "required": ["key", "value"],
                    "additionalProperties": False,
                },
            },
            "uncertain": {"type": "string"},
        },
        "required": ["name", "category", "quantity", "description", "attributes", "uncertain"],
        "additionalProperties": False,
    }
    if tag_names:  # an empty enum isn't valid
        schema["properties"]["tags"] = {
            "type": "array",
            "items": {"type": "string", "enum": tag_names},
        }
        schema["required"].append("tags")
    return schema


def _ordered_fields(schema: dict[str, Any] | None) -> dict[str, Any]:
    """Category fields in the order set on the Tags & categories page."""
    fields = sorted((schema or {}).items(), key=lambda kv: (kv[1] or {}).get("order", 0))
    return {k: {n: v for n, v in (f or {}).items() if n != "order"} for k, f in fields}


async def _context(db: DB, n_examples: int) -> tuple[list[Category], list[Tag], str]:
    categories = list(await db.scalars(select(Category).order_by(Category.name)))
    tags = list(await db.scalars(select(Tag).order_by(Tag.name)))
    recent = list(
        await db.scalars(
            select(Item).order_by(Item.updated_at.desc()).limit(n_examples)
        )
    )
    recent.reverse()  # oldest first, newest last (closest to the photos)

    cats = [
        {"name": c.name, "attribute_schema": _ordered_fields(c.attribute_schema)} for c in categories
    ]
    examples = [
        {
            "name": i.name,
            "category": i.category.name if i.category else "",
            "quantity": i.quantity,
            "description": i.description or "",
            "tags": [t.name for t in i.tags],
            "attributes": i.attributes or {},
        }
        for i in recent
    ]
    text = (
        "<categories>\n"
        + (json.dumps(cats, ensure_ascii=False, indent=1) if cats else "(none yet)")
        + "\n</categories>\n\n<tags>\n"
        + (json.dumps([t.name for t in tags], ensure_ascii=False) if tags else "(none yet)")
        + "\n</tags>\n\n<style_examples>\n"
        + (
            "\n".join(json.dumps(e, ensure_ascii=False) for e in examples)
            if examples
            else "(no items saved yet)"
        )
        + "\n</style_examples>"
    )
    return categories, tags, text


@router.post("/suggest", response_model=SuggestionOut)
async def suggest(
    db: DB,
    _: CurrentUser,
    photos: Annotated[list[UploadFile] | None, File()] = None,
    extra_photos: Annotated[list[UploadFile] | None, File()] = None,
    hint: Annotated[str, Form(max_length=500)] = "",
) -> SuggestionOut:
    settings = get_settings()
    cfg = await claude.load_config(db)
    if cfg.api_key is None:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Claude isn't set up yet. Add an API key on the Settings page.",
        )
    client = claude.client_for(cfg.api_key)

    photos, extra_photos = photos or [], extra_photos or []
    if not photos and not extra_photos:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Add at least one photo")
    if len(photos) + len(extra_photos) > settings.intake_max_photos:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, f"Use at most {settings.intake_max_photos} photos"
        )

    limit = settings.max_upload_mb * 1024 * 1024
    content: list[dict[str, Any]] = []
    labelled = [(p, "item") for p in photos] + [(p, "extra") for p in extra_photos]
    for i, (photo, kind) in enumerate(labelled, 1):
        if kind == "item" and i == 1:
            content.append({"type": "text", "text": "Item photos:"})
        if kind == "extra" and i == len(photos) + 1:
            content.append({"type": "text", "text": "Extra photos (context and counting only):"})
        data = await photo.read(limit + 1)
        if len(data) > limit:
            raise HTTPException(
                status.HTTP_413_CONTENT_TOO_LARGE,
                f"Photo {i} is larger than {settings.max_upload_mb} MB",
            )
        try:
            jpeg = await run_in_threadpool(media.for_vision, data)
        except media.BadImage as e:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Photo {i}: {e}")
        content.append(
            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": "image/jpeg",
                    "data": standard_b64encode(jpeg).decode("ascii"),
                },
            }
        )

    categories, tags, context = await _context(db, cfg.style_examples)
    prompt = context + "\n\nDraft the inventory record for the item in these photos."
    if hint.strip():
        prompt += f"\n\n<owner_note>\n{hint.strip()}\n</owner_note>"
    content.append({"type": "text", "text": prompt})

    params: dict[str, Any] = {
        "model": cfg.model,
        "max_tokens": 16000,
        "system": SYSTEM,
        "messages": [{"role": "user", "content": content}],
        "output_config": {
            "effort": cfg.effort,
            "format": {
                "type": "json_schema",
                "schema": _schema([c.name for c in categories], [t.name for t in tags]),
            },
        },
    }
    if cfg.model in claude.FALLBACK_MODELS:
        # If a safety classifier declines, retry on the server's default fallback model.
        params["betas"] = ["server-side-fallback-2026-07-01"]
        params["fallbacks"] = "default"
    try:
        resp = await client.beta.messages.create(**params)
    except anthropic.AuthenticationError:
        log.error("Anthropic rejected the API key")
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "The Claude API key was rejected. Check it on the Settings page.")
    except anthropic.RateLimitError:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Claude is rate limited; try again shortly")
    except anthropic.APITimeoutError:
        raise HTTPException(status.HTTP_504_GATEWAY_TIMEOUT, "Claude took too long; try again")
    except anthropic.APIStatusError as e:
        log.error("Claude API error %s: %s", e.status_code, e.message)
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"Claude API error ({e.status_code})")
    except anthropic.APIConnectionError:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Couldn't reach the Claude API")

    log.info(
        "intake: model=%s in=%s out=%s stop=%s",
        resp.model, resp.usage.input_tokens, resp.usage.output_tokens, resp.stop_reason,
    )
    if resp.stop_reason == "refusal":
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Claude declined to describe these photos")
    if resp.stop_reason == "max_tokens":
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Claude's answer was cut off; try again")

    text = next((b.text for b in resp.content if b.type == "text"), "")
    try:
        out = json.loads(text)
    except json.JSONDecodeError:
        log.error("intake: unparseable reply %r", text[:500])
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Claude's reply couldn't be read; try again")

    by_name = {c.name: c.id for c in categories}
    attrs = [
        AttributeOut(key=str(a.get("key", "")).strip(), value=str(a.get("value", "")).strip())
        for a in out.get("attributes") or []
        if str(a.get("key", "")).strip()
    ]
    return SuggestionOut(
        name=str(out.get("name", "")).strip()[:255],
        description=str(out.get("description", "")).strip(),
        quantity=max(0, int(out.get("quantity") or 1)),
        category_id=by_name.get(out.get("category") or ""),
        tag_ids=[t.id for t in tags if t.name in (out.get("tags") or [])],
        attributes=attrs,
        uncertain=re.sub(r"\s+", " ", str(out.get("uncertain", ""))).strip(),
    )
