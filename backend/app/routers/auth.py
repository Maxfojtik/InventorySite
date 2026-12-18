import logging
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Cookie, HTTPException, Request, Response, status
from sqlalchemy import delete, select

from ..config import get_settings
from ..deps import DB, CurrentUser
from ..models import User, UserSession
from ..schemas import LoginIn, UserOut
from ..security import hash_password, hash_token, needs_rehash, new_session_token, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])
log = logging.getLogger("inventory.auth")
settings = get_settings()


def _set_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        settings.session_cookie_name,
        token,
        max_age=settings.session_ttl_hours * 3600,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )


@router.post("/login", response_model=UserOut)
async def login(body: LoginIn, request: Request, response: Response, db: DB) -> User:
    now = datetime.now(UTC)
    fail = HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid credentials or account temporarily locked")
    client = request.client.host if request.client else "?"

    user = await db.scalar(select(User).where(User.username == body.username))

    if user and user.locked_until and user.locked_until > now:
        log.warning("login while locked: user=%s ip=%s", body.username, client)
        raise fail

    if not verify_password(user.password_hash if user else None, body.password) or not (
        user and user.is_active
    ):
        if user:
            user.failed_logins += 1
            if user.failed_logins >= settings.max_failed_logins:
                user.locked_until = now + timedelta(minutes=settings.lockout_minutes)
                user.failed_logins = 0
            await db.commit()
        log.warning("failed login: user=%s ip=%s", body.username, client)
        raise fail

    user.failed_logins = 0
    user.locked_until = None
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)

    # Drop this user's expired sessions while we're here
    await db.execute(
        delete(UserSession).where(UserSession.user_id == user.id, UserSession.expires_at <= now)
    )

    token = new_session_token()
    db.add(
        UserSession(
            token_hash=hash_token(token),
            user_id=user.id,
            expires_at=now + timedelta(hours=settings.session_ttl_hours),
            user_agent=(request.headers.get("user-agent") or "")[:255],
        )
    )
    await db.commit()
    _set_cookie(response, token)
    log.info("login: user=%s ip=%s", user.username, client)
    return user


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    response: Response,
    db: DB,
    session_token: Annotated[str | None, Cookie(alias=settings.session_cookie_name)] = None,
) -> None:
    if session_token:
        await db.execute(delete(UserSession).where(UserSession.token_hash == hash_token(session_token)))
        await db.commit()
    response.delete_cookie(settings.session_cookie_name, path="/")


@router.get("/me", response_model=UserOut)
async def me(user: CurrentUser) -> User:
    return user
