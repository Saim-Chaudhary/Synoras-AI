"""Registration and login rules (SDD 6.1; SRS FR-1, FR-2, BR-9, BR-10).

This file decides; it knows nothing about HTTP. It raises AuthError and the API file turns
that into a status code.
"""

import hashlib
from datetime import datetime, timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import clock
from app.core.passwords import MIN_PASSWORD_LENGTH, password_problem
from app.core.security import hash_password, spend_time_like_a_real_check, verify_password
from app.models.admin import PasswordResetToken
from app.models.user import LoginThrottle, RevokedToken, User

MAX_FAILED_ATTEMPTS = 5  # FR-2
LOCK_DURATION = timedelta(minutes=15)  # FR-2


THROTTLE_KEEP = timedelta(days=1)  # a login_throttle row older than this is forgotten


class AuthError(Exception):
    """kind is one of: email_taken, weak_password, invalid_login, locked, wrong_password,
    bad_reset_link, last_admin."""

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind
        self.message = message


def normalize_email(email: str) -> str:
    """Emails are saved in lower case, so "Ali@Mail.com" and "ali@mail.com" are one account."""
    return email.strip().lower()


def register_user(db: Session, name: str, email: str, password: str) -> User:
    problem = password_problem(password)
    if problem:
        raise AuthError("weak_password", problem)

    email = normalize_email(email)
    if db.scalar(select(User).where(User.email == email)) is not None:
        raise AuthError("email_taken", "Email already used")

    user = User(name=name.strip(), email=email, password_hash=hash_password(password), last_login_at=clock.now())
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        # Two people registered the same email at the same moment: the database's UNIQUE rule
        # lets only one through, and the other lands here.
        db.rollback()
        raise AuthError("email_taken", "Email already used") from None
    db.refresh(user)  # loads the values the database filled in (role, status, ...)
    return user


def _is_locked(user: User, now: datetime) -> bool:
    return user.locked_until is not None and user.locked_until > now


def _count_failure(row: User | LoginThrottle, now: datetime) -> None:
    """One more wrong password. The 5th in a row starts the 15 minute lock (SDD 6.1)."""
    row.failed_attempts += 1
    if row.failed_attempts >= MAX_FAILED_ATTEMPTS:
        row.locked_until = now + LOCK_DURATION
        row.failed_attempts = 0


def _email_hash(email: str) -> str:
    return hashlib.sha256(email.encode()).hexdigest()


def _fail_without_account(db: Session, email: str, password: str, now: datetime) -> None:
    """Answer a login for an email with no usable account EXACTLY like one with a real account:
    the same slow work, the same count, the same lock after 5 (so "locked" never shows that an
    email exists, FR-2). Always raises."""
    key = _email_hash(email)
    row = db.scalar(select(LoginThrottle).where(LoginThrottle.email_hash == key).with_for_update())
    if row is not None and row.locked_until is not None and row.locked_until > now:
        raise AuthError("locked", "Login is locked, try again later")
    spend_time_like_a_real_check(password)
    try:
        if row is None:
            db.execute(delete(LoginThrottle).where(LoginThrottle.updated_at < now - THROTTLE_KEEP))
            row = LoginThrottle(email_hash=key, failed_attempts=0, updated_at=now)
            db.add(row)
        _count_failure(row, now)
        row.updated_at = now
        db.commit()
    except IntegrityError:  # two guesses at the same instant: the other one made the row
        db.rollback()
    raise AuthError("invalid_login", "Invalid login")


def authenticate(
    db: Session, email: str, password: str, *, now: datetime | None = None
) -> User:
    """Check an email and password. Returns the user, or raises AuthError."""
    now = now or clock.now()
    email = normalize_email(email)

    # FOR UPDATE locks this user's row until we commit, so two wrong guesses sent at the same
    # instant are counted one after the other and cannot both read the same "failed" number.
    user = db.scalar(select(User).where(User.email == email).with_for_update())

    # Unknown email and deactivated account get the same answer as a wrong password.
    if user is None or user.status == "Deactivated":
        _fail_without_account(db, email, password, now)

    if _is_locked(user, now):
        raise AuthError("locked", "Login is locked, try again later")

    if not verify_password(password, user.password_hash):
        _count_failure(user, now)
        db.commit()  # save the count BEFORE raising, or the error would undo it
        raise AuthError("invalid_login", "Invalid login")

    user.failed_attempts = 0
    user.locked_until = None
    user.last_login_at = now
    db.commit()
    return user


# ---------- the account (decisions A79 to A82) ----------


def check_own_password(db: Session, user: User, password: str, *, now: datetime | None = None) -> None:
    """For actions that need the password again (change password, delete account).

    A wrong password counts like a wrong login: 5 in a row lock the account for 15 minutes, which
    also stops anybody who got hold of a session from guessing the password here."""
    now = now or clock.now()
    db.refresh(user, with_for_update=True)  # count one guess at a time
    if _is_locked(user, now):
        db.rollback()
        raise AuthError("locked", "Too many wrong passwords. Try again later")
    if not verify_password(password, user.password_hash):
        _count_failure(user, now)
        db.commit()
        raise AuthError("wrong_password", "That password is not correct")
    user.failed_attempts = 0
    user.locked_until = None


def end_all_sessions(db: Session, user: User) -> None:
    """Every token made so far stops working (the version is one higher). Does not commit."""
    db.execute(
        update(User).where(User.user_id == user.user_id).values(token_version=User.token_version + 1)
    )
    db.refresh(user)


def end_session(db: Session, user: User, jti: str | None, expires_at: datetime) -> None:
    """Sign out the one token. A token from before sessions existed has no id: then all end."""
    if jti is None:
        end_all_sessions(db, user)
    elif db.get(RevokedToken, jti) is None:
        db.add(RevokedToken(jti=jti, user_id=user.user_id, expires_at=expires_at))
    db.execute(delete(RevokedToken).where(RevokedToken.expires_at < clock.now()))  # forget the dead ones
    db.commit()


def change_password(db: Session, user: User, current: str, new: str, *, now: datetime | None = None) -> None:
    """Check the current password, save the new one and end every session (the caller then gives
    THIS device a fresh token)."""
    check_own_password(db, user, current, now=now)
    problem = password_problem(new, too_short=f"Use at least {MIN_PASSWORD_LENGTH} characters")
    if problem:
        db.rollback()
        raise AuthError("weak_password", problem)
    if new == current:
        db.rollback()
        raise AuthError("weak_password", "The new password must be different from the current one")
    user.password_hash = hash_password(new)
    end_all_sessions(db, user)
    db.commit()


# ---------- password reset links (made by an administrator, decisions on admin) ----------

BAD_LINK = "This reset link is not valid any more. Ask your administrator for a new one."


def reset_token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def reset_password(db: Session, token: str, new: str) -> None:
    """Set a new password with a reset link: once only, within an hour. Ends every session and
    clears the lock."""
    problem = password_problem(new, too_short=f"Use at least {MIN_PASSWORD_LENGTH} characters")  # before the link is used up
    if problem:
        raise AuthError("weak_password", problem)
    now = clock.now()
    # one UPDATE claims the link, so two requests at the same moment cannot both use it
    user_id = db.scalar(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.token_hash == reset_token_hash(token),
            PasswordResetToken.used_at.is_(None),
            PasswordResetToken.expires_at > now,
        )
        .values(used_at=now)
        .returning(PasswordResetToken.user_id)
    )
    user = db.get(User, user_id) if user_id is not None else None
    if user is None or user.status != "Active":
        db.rollback()
        raise AuthError("bad_reset_link", BAD_LINK)
    user.password_hash = hash_password(new)
    user.failed_attempts = 0
    user.locked_until = None
    end_all_sessions(db, user)
    db.commit()


def rename_user(db: Session, user: User, name: str) -> User:
    user.name = name.strip()
    db.commit()
    db.refresh(user)
    return user
