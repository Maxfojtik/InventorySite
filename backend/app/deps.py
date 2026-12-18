from datetime import UTC, datetime
from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .config import get_settings
from .db import get_db
from .models import User, UserSession
from .security import hash_token

DB = Annotated[AsyncSession, Depends(get_db)]


async def current_user(
    db: DB,
    session_token: Annotated[str | None, Cookie(alias=get_settings().session_cookie_name)] = None,
) -> User:
    unauthorized = HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    if not session_token:
        raise unauthorized
    sess = await db.scalar(
        select(UserSession).where(UserSession.token_hash == hash_token(session_token))
    )
    if sess is None or sess.expires_at <= datetime.now(UTC) or not sess.user.is_active:
        raise unauthorized
    return sess.user


CurrentUser = Annotated[User, Depends(current_user)]
