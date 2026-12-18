"""Claude settings and client for the Intake page.

Settings saved on the Settings page (app_settings table) win; INV_* values in
the env file are the fallback. The API key never leaves the server: the API
only ever reports whether one is set and its last four characters.
"""

from dataclasses import dataclass

import anthropic
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .config import get_settings
from .models import AppSetting

MODELS = {
    "claude-opus-5-5": "Claude Opus 5.5 (recommended)",
    "claude-sonnet-5-5": "Claude Sonnet 5.5 (faster, cheaper)",
    "claude-haiku-5-5": "Claude Haiku 5.5 (fastest, cheapest)",
    "claude-fable-5-2": "Claude Fable 5.2 (most capable, most expensive)",
}
# Models that accept the server-side refusal fallback (fallbacks: "default").
FALLBACK_MODELS = {"claude-opus-5-5", "claude-sonnet-5-5", "claude-fable-5-2"}
EFFORTS = ["low", "medium", "high", "xhigh", "max"]

K_API_KEY = "claude.api_key"
K_MODEL = "claude.model"
K_EFFORT = "claude.effort"
K_EXAMPLES = "claude.style_examples"
KEYS = (K_API_KEY, K_MODEL, K_EFFORT, K_EXAMPLES)


@dataclass
class ClaudeConfig:
    api_key: str | None
    key_source: str | None  # "settings" | "env" | None
    model: str
    effort: str
    style_examples: int

    @property
    def key_hint(self) -> str | None:
        return f"…{self.api_key[-4:]}" if self.api_key and len(self.api_key) > 8 else None


async def load_config(db: AsyncSession) -> ClaudeConfig:
    env = get_settings()
    rows = {
        r.key: r.value
        for r in await db.scalars(select(AppSetting).where(AppSetting.key.in_(KEYS)))
    }
    if rows.get(K_API_KEY):
        key, source = rows[K_API_KEY], "settings"
    elif env.anthropic_api_key is not None:
        key, source = env.anthropic_api_key.get_secret_value(), "env"
    else:
        key, source = None, None
    model = rows.get(K_MODEL) or env.intake_model
    effort = rows.get(K_EFFORT) or env.intake_effort
    try:
        examples = int(rows[K_EXAMPLES]) if K_EXAMPLES in rows else env.intake_style_examples
    except ValueError:
        examples = env.intake_style_examples
    return ClaudeConfig(key, source, model, effort, examples)


async def save_settings(db: AsyncSession, values: dict[str, str | None]) -> None:
    """Upsert (value) or delete (None) settings, then commit."""
    for key, value in values.items():
        row = await db.get(AppSetting, key)
        if value is None:
            if row is not None:
                await db.delete(row)
        elif row is None:
            db.add(AppSetting(key=key, value=value))
        else:
            row.value = value
    await db.commit()


_client: anthropic.AsyncAnthropic | None = None
_client_key: str | None = None


def client_for(api_key: str) -> anthropic.AsyncAnthropic:
    """One client per process, rebuilt when the key changes."""
    global _client, _client_key
    if _client is None or _client_key != api_key:
        _client = anthropic.AsyncAnthropic(
            api_key=api_key, timeout=get_settings().intake_timeout_s, max_retries=1
        )
        _client_key = api_key
    return _client
