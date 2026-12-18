"""Admin CLI. There is no public sign-up; create users here.

    python -m app.cli create-user max
    python -m app.cli set-password max
    python -m app.cli unlock max
    python -m app.cli revoke-sessions max
"""

import argparse
import asyncio
import getpass
import sys

from sqlalchemy import delete, select

from .db import SessionLocal, engine
from .models import User, UserSession
from .security import hash_password

MIN_PASSWORD_LEN = 12


def _prompt_password() -> str:
    if sys.stdin.isatty():
        pw = getpass.getpass("Password: ")
        if pw != getpass.getpass("Confirm: "):
            sys.exit("Passwords do not match")
    else:  # piped: `echo "$PW" | python -m app.cli create-user max`
        pw = sys.stdin.readline().rstrip("\n")
    if len(pw) < MIN_PASSWORD_LEN:
        sys.exit(f"Password must be at least {MIN_PASSWORD_LEN} characters")
    return pw


async def _get_user(db, username: str) -> User:
    user = await db.scalar(select(User).where(User.username == username))
    if user is None:
        sys.exit(f"No such user: {username}")
    return user


async def main(args: argparse.Namespace) -> None:
    async with SessionLocal() as db:
        if args.cmd == "create-user":
            if await db.scalar(select(User).where(User.username == args.username)):
                sys.exit(f"User exists: {args.username}")
            db.add(User(username=args.username, password_hash=hash_password(_prompt_password())))
            print(f"Created {args.username}")
        elif args.cmd == "set-password":
            user = await _get_user(db, args.username)
            user.password_hash = hash_password(_prompt_password())
            await db.execute(delete(UserSession).where(UserSession.user_id == user.id))
            print(f"Password updated; sessions revoked for {args.username}")
        elif args.cmd == "unlock":
            user = await _get_user(db, args.username)
            user.failed_logins, user.locked_until = 0, None
            print(f"Unlocked {args.username}")
        elif args.cmd == "revoke-sessions":
            user = await _get_user(db, args.username)
            await db.execute(delete(UserSession).where(UserSession.user_id == user.id))
            print(f"Sessions revoked for {args.username}")
        await db.commit()
    await engine.dispose()


if __name__ == "__main__":
    p = argparse.ArgumentParser(prog="python -m app.cli")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("create-user", "set-password", "unlock", "revoke-sessions"):
        sub.add_parser(name).add_argument("username")
    asyncio.run(main(p.parse_args()))
