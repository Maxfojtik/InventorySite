"""Self-update from the web UI.

The API runs as the unprivileged `inventory` user and can't update itself. It
only writes a timestamp to settings.update_trigger. The systemd unit
inventory-update.path watches that file and starts inventory-update.service
as root, which pulls the configured branch from GitHub and redeploys. Nothing
from the request reaches that service, so the most a compromised session can
do is redeploy what's already on GitHub.
"""

import asyncio
import logging
import os
from datetime import UTC, datetime
from subprocess import DEVNULL, PIPE

from fastapi import APIRouter, HTTPException, status

from ..config import get_settings
from ..deps import CurrentUser

router = APIRouter(prefix="/api/system", tags=["system"])
log = logging.getLogger("inventory.update")

LOG_TAIL_LINES = 80


async def _git(*args: str, timeout: float = 15.0) -> str | None:
    src = get_settings().src_dir
    if not (src / ".git").exists():
        return None
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_SSH_COMMAND": "ssh -o BatchMode=yes"}
    try:
        proc = await asyncio.create_subprocess_exec(
            "git", "-C", str(src), *args, stdout=PIPE, stderr=PIPE, stdin=DEVNULL, env=env
        )
    except (OSError, NotImplementedError) as e:
        log.warning("git %s: %s", args[0], e)
        return None
    try:
        out, err = await asyncio.wait_for(proc.communicate(), timeout)
    except TimeoutError:
        proc.kill()
        await proc.wait()
        log.warning("git %s: timed out after %ss", args[0], timeout)
        return None
    if proc.returncode != 0:
        log.warning("git %s failed (%s): %s", args[0], proc.returncode, err.decode(errors="replace").strip()[:500])
        return None
    return out.decode(errors="replace").strip()


def _read_status() -> dict:
    """Last run as written by inventory-update.service: '<state> <iso time>'.
    state is 'running', 'success', or a systemd failure result such as 'exit-code'."""
    d = get_settings().update_state_dir
    try:
        state, _, at = (d / "status").read_text().strip().partition(" ")
    except OSError:
        return {"state": None, "at": None, "log": ""}
    try:
        lines = (d / "update.log").read_text(errors="replace").splitlines()
    except OSError:
        lines = []
    return {"state": state or None, "at": at or None, "log": "\n".join(lines[-LOG_TAIL_LINES:])}


@router.get("/update")
async def update_info(_: CurrentUser, check: bool = False) -> dict:
    settings = get_settings()
    current = None
    if (line := await _git("log", "-1", "--format=%H%x00%s%x00%cI")) and line.count("\0") == 2:
        sha, subject, date = line.split("\0")
        current = {"commit": sha, "subject": subject, "date": date}
    branch = await _git("rev-parse", "--abbrev-ref", "HEAD")

    latest = None
    if check and branch:
        if out := await _git("ls-remote", "--heads", "origin", f"refs/heads/{branch}"):
            latest = {"commit": out.split()[0]}

    return {
        "enabled": settings.update_trigger.parent.is_dir(),
        "branch": branch,
        "current": current,
        "latest": latest,
        "update_available": bool(current and latest and current["commit"] != latest["commit"]),
        "last_run": _read_status(),
    }


@router.post("/update", status_code=status.HTTP_202_ACCEPTED)
async def request_update(user: CurrentUser) -> dict:
    trigger = get_settings().update_trigger
    if not trigger.parent.is_dir():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Self-update isn't set up on this server")
    if _read_status()["state"] == "running":
        raise HTTPException(status.HTTP_409_CONFLICT, "An update is already running")
    trigger.write_text(datetime.now(UTC).isoformat() + "\n")
    log.warning("update requested by user=%s", user.username)
    return {"requested": True}
