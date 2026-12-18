from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Read from environment variables (prefix INV_) or backend/.env in dev.

    In the LXC these come from /etc/inventory/inventory.env via systemd.
    """

    model_config = SettingsConfigDict(env_prefix="INV_", env_file=".env", extra="ignore")

    # postgresql+asyncpg://user:pass@host:5432/db
    # In the LXC: unix socket + peer auth, no password:
    #   postgresql+asyncpg://inventory@/inventory?host=/var/run/postgresql
    database_url: str = "postgresql+asyncpg://inventory:inventory@localhost:5432/inventory"

    debug: bool = False  # enables /api/docs; never on in prod

    session_cookie_name: str = "inv_session"
    session_ttl_hours: int = 24 * 14
    cookie_secure: bool = True  # set False only for local http dev

    # Per-account lockout after repeated failed logins
    max_failed_logins: int = 5
    lockout_minutes: int = 15

    # Item pictures. In the LXC this is a bind mount of the DATA ZFS pool.
    media_dir: Path = Path("/srv/inventory/media")
    max_upload_mb: int = 20  # nginx client_max_body_size must be larger
    max_images_per_item: int = 20

    # Self-update from the web UI (see deploy/lxc/inventory-update.*).
    src_dir: Path = Path("/opt/inventory/src")  # git checkout
    update_trigger: Path = Path("/srv/inventory/run/update-request")  # written by the API
    update_state_dir: Path = Path("/var/lib/inventory-update")  # status + log, root-owned


@lru_cache
def get_settings() -> Settings:
    return Settings()
