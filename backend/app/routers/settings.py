"""Settings page API: Claude configuration for the Intake page.

The API key is write-only: it can be set, replaced or removed, but no
response ever contains it, only whether one is set and its last 4 characters.
"""

import logging

import anthropic
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field, SecretStr

from .. import claude
from ..deps import DB, CurrentUser

router = APIRouter(prefix="/api/settings", tags=["settings"])
log = logging.getLogger(__name__)


class ClaudeSettingsOut(BaseModel):
    key_set: bool
    key_source: str | None  # "settings" | "env" | None
    key_hint: str | None
    model: str
    effort: str
    style_examples: int
    models: dict[str, str]
    efforts: list[str]


class ClaudeSettingsIn(BaseModel):
    # Omitted / null = keep the current key. Empty string is rejected; use clear_key.
    api_key: SecretStr | None = Field(default=None, max_length=512)
    clear_key: bool = False
    model: str
    effort: str
    style_examples: int = Field(ge=0, le=200)


class TestOut(BaseModel):
    ok: bool
    message: str


def _out(cfg: claude.ClaudeConfig) -> ClaudeSettingsOut:
    return ClaudeSettingsOut(
        key_set=cfg.api_key is not None,
        key_source=cfg.key_source,
        key_hint=cfg.key_hint,
        model=cfg.model,
        effort=cfg.effort,
        style_examples=cfg.style_examples,
        models=claude.MODELS,
        efforts=claude.EFFORTS,
    )


@router.get("/claude", response_model=ClaudeSettingsOut)
async def get_claude(db: DB, _: CurrentUser) -> ClaudeSettingsOut:
    return _out(await claude.load_config(db))


@router.put("/claude", response_model=ClaudeSettingsOut)
async def put_claude(body: ClaudeSettingsIn, db: DB, user: CurrentUser) -> ClaudeSettingsOut:
    if body.model not in claude.MODELS:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unknown model")
    if body.effort not in claude.EFFORTS:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unknown effort level")

    values: dict[str, str | None] = {
        claude.K_MODEL: body.model,
        claude.K_EFFORT: body.effort,
        claude.K_EXAMPLES: str(body.style_examples),
    }
    if body.clear_key:
        values[claude.K_API_KEY] = None
    elif body.api_key is not None:
        key = body.api_key.get_secret_value().strip()
        if not key.startswith("sk-ant-") or any(c.isspace() for c in key):
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, "That doesn't look like an Anthropic API key (sk-ant-…)"
            )
        values[claude.K_API_KEY] = key
    await claude.save_settings(db, values)
    log.warning(
        "Claude settings changed by user=%s (key %s)",
        user.username,
        "removed" if body.clear_key else "replaced" if body.api_key is not None else "unchanged",
    )
    return _out(await claude.load_config(db))


@router.post("/claude/test", response_model=TestOut)
async def test_claude(db: DB, _: CurrentUser) -> TestOut:
    """Check the key and model with a free Models API lookup (no tokens used)."""
    cfg = await claude.load_config(db)
    if cfg.api_key is None:
        return TestOut(ok=False, message="No API key is set.")
    try:
        m = await claude.client_for(cfg.api_key).models.retrieve(cfg.model)
    except anthropic.AuthenticationError:
        return TestOut(ok=False, message="The API key was rejected.")
    except anthropic.PermissionDeniedError:
        return TestOut(ok=False, message="The key works but has no access to this model.")
    except anthropic.NotFoundError:
        return TestOut(ok=False, message=f"The API doesn't know the model {cfg.model}.")
    except anthropic.APIStatusError as e:
        return TestOut(ok=False, message=f"Claude API error ({e.status_code}).")
    except anthropic.APIConnectionError:
        return TestOut(ok=False, message="Couldn't reach the Claude API from the server.")
    return TestOut(ok=True, message=f"Connected. {m.display_name} is available.")
