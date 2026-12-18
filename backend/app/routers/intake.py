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
from fastapi import APIRouter, Form, HTTPException, UploadFile, status
from pydantic import BaseModel
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from .. import media
from ..config import get_settings
from ..deps import DB, CurrentUser
from ..models import Category, Item

router = APIRouter(prefix="/api/intake", tags=["intake"])
log = logging.getLogger(__name__)

_client: anthropic.AsyncAnthropic | None = None


def _get_client() -> anthropic.AsyncAnthropic:
    global _client
    settings = get_settings()
    if settings.anthropic_api_key is None:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Claude isn't set up on the server (INV_ANTHROPIC_API_KEY is missing).",
        )
    if _client is None:
        _client = anthropic.AsyncAnthropic(
            api_key=settings.anthropic_api_key.get_secret_value(),
            timeout=settings.intake_timeout_s,
            max_retries=1,
        )
    return _client


class AttributeOut(BaseModel):
    key: str
    value: str


class SuggestionOut(BaseModel):
    name: str
    description: str
    quantity: int
    category_id: int | None
    attributes: list[AttributeOut]
    uncertain: str  # shown to Max, not saved


class StatusOut(BaseModel):
    enabled: bool
    max_photos: int


@router.get("/status", response_model=StatusOut)
async def intake_status(_: CurrentUser) -> StatusOut:
    s = get_settings()
    return StatusOut(enabled=s.anthropic_api_key is not None, max_photos=s.intake_max_photos)


SYSTEM = """\
You catalog parts for a personal workshop inventory of tools and electronics \
components. You get one or more photos of a single item (several photos are \
different views of the same thing) and draft its inventory record.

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
- attributes: when the category has an attribute schema, use exactly those \
keys and write values in the units the schema gives, as plain numbers when the \
schema says number. Add other keys only when the examples do the same. Read \
values from labels, markings and color codes; do not invent specs you cannot \
see or reliably infer from a visible part number.
- quantity: the number of identical units visible when you can count them, \
otherwise 1.
- description: what it is and what it's for, plus anything useful seen in \
the photo (condition, markings, part numbers). Follow the examples' length.
- uncertain: one short line on anything you guessed or couldn't read, or "" \
if nothing.
"""


def _schema(category_names: list[str]) -> dict[str, Any]:
    return {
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


async def _context(db: DB) -> tuple[list[Category], str]:
    settings = get_settings()
    categories = list(await db.scalars(select(Category).order_by(Category.name)))
    recent = list(
        await db.scalars(
            select(Item).order_by(Item.updated_at.desc()).limit(settings.intake_style_examples)
        )
    )
    recent.reverse()  # oldest first, newest last (closest to the photos)

    cats = [
        {"name": c.name, "attribute_schema": c.attribute_schema or {}} for c in categories
    ]
    examples = [
        {
            "name": i.name,
            "category": i.category.name if i.category else "",
            "quantity": i.quantity,
            "description": i.description or "",
            "attributes": i.attributes or {},
        }
        for i in recent
    ]
    text = (
        "<categories>\n"
        + (json.dumps(cats, ensure_ascii=False, indent=1) if cats else "(none yet)")
        + "\n</categories>\n\n<style_examples>\n"
        + (
            "\n".join(json.dumps(e, ensure_ascii=False) for e in examples)
            if examples
            else "(no items saved yet)"
        )
        + "\n</style_examples>"
    )
    return categories, text


@router.post("/suggest", response_model=SuggestionOut)
async def suggest(
    db: DB,
    _: CurrentUser,
    photos: list[UploadFile],
    hint: Annotated[str, Form(max_length=500)] = "",
) -> SuggestionOut:
    settings = get_settings()
    client = _get_client()

    if not photos:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Add at least one photo")
    if len(photos) > settings.intake_max_photos:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, f"Use at most {settings.intake_max_photos} photos"
        )

    limit = settings.max_upload_mb * 1024 * 1024
    content: list[dict[str, Any]] = []
    for i, photo in enumerate(photos, 1):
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

    categories, context = await _context(db)
    prompt = context + "\n\nDraft the inventory record for the item in these photos."
    if hint.strip():
        prompt += f"\n\n<owner_note>\n{hint.strip()}\n</owner_note>"
    content.append({"type": "text", "text": prompt})

    try:
        resp = await client.beta.messages.create(
            model=settings.intake_model,
            max_tokens=16000,
            system=SYSTEM,
            messages=[{"role": "user", "content": content}],
            output_config={
                "effort": settings.intake_effort,
                "format": {"type": "json_schema", "schema": _schema([c.name for c in categories])},
            },
            # If a safety classifier declines, retry on the server's default fallback model.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
    except anthropic.AuthenticationError:
        log.error("Anthropic rejected the API key")
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "The server's Claude API key was rejected")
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
        attributes=attrs,
        uncertain=re.sub(r"\s+", " ", str(out.get("uncertain", ""))).strip(),
    )
