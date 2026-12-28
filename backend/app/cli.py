"""Administrator accounts from the command line: the only way to make the first one.

    uv run python -m app.cli create-admin
    uv run python -m app.cli promote-admin --email you@example.com
    uv run python -m app.cli demote-admin --email you@example.com

It works on the database of DATABASE_URL (backend/.env), shows its name and asks you to type it.
Add --database NAME to make it refuse to run anywhere else. A password is only ever typed at the
prompt (never given as an argument, which would stay in the shell history).
"""

import argparse
import getpass
import sys
from collections.abc import Callable

from pydantic import ValidationError
from sqlalchemy import select, text

from app.admin import service as admin_service
from app.core.passwords import MIN_PASSWORD_LENGTH
from app.db.session import get_session_factory
from app.models.user import User
from app.schemas.auth import RegisterRequest
from app.services.auth_service import AuthError, normalize_email, register_user


class Refused(Exception):
    pass


def check_database(db, expected: str | None, ask: Callable[[str], str]) -> None:
    configured = db.get_bind().engine.url.database
    current = db.scalar(text("SELECT current_database()"))
    if current != configured or (expected is not None and expected != current):
        raise Refused(f'Refused: connected to "{current}", expected "{expected or configured}".')
    print(f"Database: {current}")
    if ask(f'Type the database name "{current}" to continue: ').strip() != current:
        raise Refused("Cancelled: the name did not match.")


def create_admin(db, ask, ask_password, email: str | None) -> str:
    name = ask("Name: ").strip()
    email = (email or ask("Email: ")).strip()
    password = ask_password("Password: ")
    if password != ask_password("Repeat the password: "):
        raise Refused("The two passwords are not the same.")
    if len(password) < MIN_PASSWORD_LENGTH:
        raise Refused(f"Use at least {MIN_PASSWORD_LENGTH} characters.")
    try:
        RegisterRequest(name=name, email=email, password=password)  # the same checks as the sign-up form
        user = register_user(db, name, email, password)
    except ValidationError as error:
        raise Refused("Not accepted: " + "; ".join(e["msg"] for e in error.errors())) from None
    except AuthError as error:
        raise Refused(f"{error.message}. To make an existing account an administrator use promote-admin.") from None
    admin_service.set_role(db, None, user.user_id, admin_service.ADMIN)
    return f"Administrator created: {user.email}"


def change_role(db, ask, email: str | None, role: str) -> str:
    email = normalize_email(email or ask("Email: "))
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        raise Refused("There is no account with that email.")
    if ask(f"Make {user.email} ({user.name}) a {role}? Type yes: ").strip().lower() != "yes":
        raise Refused("Cancelled.")
    try:
        admin_service.set_role(db, None, user.user_id, role)
    except admin_service.AdminError as error:
        raise Refused(error.message) from None
    return f"{user.email} is now: {role}"


def main(
    argv: list[str] | None = None,
    *,
    ask: Callable[[str], str] = input,
    ask_password: Callable[[str], str] = getpass.getpass,
    session_factory=None,
) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description="Administrator accounts.")
    parser.add_argument("command", choices=["create-admin", "promote-admin", "demote-admin"])
    parser.add_argument("--email")
    parser.add_argument("--database", help="refuse to run unless the database has this name")
    args = parser.parse_args(argv)
    try:
        with (session_factory or get_session_factory())() as db:
            check_database(db, args.database, ask)
            if args.command == "create-admin":
                print(create_admin(db, ask, ask_password, args.email))
            else:
                role = admin_service.ADMIN if args.command == "promote-admin" else "User"
                print(change_role(db, ask, args.email, role))
    except (Refused, KeyboardInterrupt, EOFError) as error:
        print(str(error) or "Cancelled.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
