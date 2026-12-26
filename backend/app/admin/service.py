"""Managing user accounts (SRS FR-25, BR-25, BR-26).

Nothing here reads what a user wrote. The user list shows the account fields and four COUNTS.
"""

import logging
import secrets
import smtplib
from datetime import timedelta
from email.message import EmailMessage

from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from app.core import clock
from app.core.config import Settings
from app.models.admin import AdminAction, PasswordResetToken
from app.models.chat import Chat
from app.models.document import Document
from app.models.memory import Memory
from app.models.project import Project
from app.models.user import User
from app.services.auth_service import end_all_sessions, reset_token_hash

logger = logging.getLogger(__name__)

ADMIN = "Administrator"


class AdminError(Exception):
    """kind is one of: not_found, self, last_admin, not_active."""

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind
        self.message = message


def log_action(db: Session, admin_id: int | None, target_user_id: int, action: str) -> None:
    db.add(AdminAction(admin_id=admin_id, target_user_id=target_user_id, action=action, created_at=clock.now()))


def _active_admins(db: Session) -> list[int]:
    """The ids of the active administrators, their rows LOCKED until commit: two admins cannot
    deactivate each other at the same moment and leave none."""
    return list(db.scalars(
        select(User.user_id).where(User.role == ADMIN, User.status == "Active").order_by(User.user_id).with_for_update()
    ))


def is_last_active_admin(db: Session, user: User) -> bool:
    return user.role == ADMIN and user.status == "Active" and _active_admins(db) == [user.user_id]


def _target(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise AdminError("not_found", "User not found")
    return user


def deactivate(db: Session, admin_id: int | None, user_id: int) -> User:
    if admin_id == user_id:
        raise AdminError("self", "You cannot deactivate your own account.")
    admins = _active_admins(db)
    if admin_id is not None and admin_id not in admins:  # deactivated while this request waited
        raise AdminError("not_active", "Your account is no longer an active administrator.")
    user = _target(db, user_id)
    if admins == [user_id]:
        raise AdminError("last_admin", "This is the only active administrator.")
    if user.status == "Active":
        user.status = "Deactivated"
        end_all_sessions(db, user)  # also stops old tokens from coming back after a reactivation
        db.execute(delete(PasswordResetToken).where(PasswordResetToken.user_id == user_id))
        log_action(db, admin_id, user_id, "deactivate")
    db.commit()
    return user


def reactivate(db: Session, admin_id: int | None, user_id: int) -> User:
    user = _target(db, user_id)
    if user.status != "Active":
        user.status = "Active"
        user.failed_attempts, user.locked_until = 0, None
        log_action(db, admin_id, user_id, "reactivate")
    db.commit()
    return user


def set_role(db: Session, admin_id: int | None, user_id: int, role: str) -> User:
    """Promote or demote (used by the command line). The last active administrator stays one."""
    admins = _active_admins(db)
    user = _target(db, user_id)
    if user.role == role:
        db.commit()
        return user
    if role != ADMIN and admins == [user_id]:
        raise AdminError("last_admin", "This is the only active administrator.")
    user.role = role
    log_action(db, admin_id, user_id, "promote" if role == ADMIN else "demote")
    db.commit()
    return user


# ---------- the user list ----------


def list_users(db: Session, search: str, limit: int, offset: int) -> tuple[int, list[dict]]:
    where = []
    if search.strip():
        words = search.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        where.append(or_(User.name.ilike(f"%{words}%", escape="\\"), User.email.ilike(f"%{words}%", escape="\\")))

    def count(model, *conditions):
        return (select(func.count()).select_from(model).where(model.user_id == User.user_id, *conditions)
                .correlate(User).scalar_subquery())

    total = db.scalar(select(func.count()).select_from(User).where(*where))
    rows = db.execute(
        select(
            User.user_id, User.name, User.email, User.role, User.status, User.created_at, User.last_login_at,
            count(Chat).label("chats"),
            count(Document).label("documents"),
            count(Memory).label("memories"),
            count(Project).label("projects"),
        ).where(*where).order_by(User.user_id).limit(limit).offset(offset)
    )
    return total, [dict(row._mapping) for row in rows]


def recent_actions(db: Session, limit: int = 50) -> list[dict]:
    """The admin log with the names of those who still have an account."""
    rows = list(db.scalars(select(AdminAction).order_by(AdminAction.action_id.desc()).limit(limit)))
    ids = {r.admin_id for r in rows if r.admin_id} | {r.target_user_id for r in rows}
    emails = dict(db.execute(select(User.user_id, User.email).where(User.user_id.in_(ids))).all())

    def who(user_id: int | None) -> str:
        if user_id is None:
            return "command line"
        return emails.get(user_id, f"deleted account #{user_id}")

    return [
        {"action_id": r.action_id, "admin": who(r.admin_id), "target": who(r.target_user_id),
         "action": r.action, "created_at": r.created_at}
        for r in rows
    ]


# ---------- password reset links ----------


def create_reset_link(db: Session, admin_id: int, user_id: int, settings: Settings) -> dict:
    """A new one-hour link (older unused ones stop working). The token is in the part after "#",
    which a browser never sends to any server, so it cannot end up in a web server's log."""
    user = _target(db, user_id)
    if user.status != "Active":
        raise AdminError("not_active", "Reactivate the account before sending a reset link.")
    token = secrets.token_urlsafe(32)
    expires = clock.now() + timedelta(minutes=settings.reset_link_minutes)
    db.execute(delete(PasswordResetToken).where(PasswordResetToken.user_id == user_id))
    db.add(PasswordResetToken(token_hash=reset_token_hash(token), user_id=user_id, expires_at=expires, created_at=clock.now()))
    log_action(db, admin_id, user_id, "reset_link")
    db.commit()
    link = f"{settings.frontend_origin.rstrip('/')}/reset-password#token={token}"
    emailed, problem = _email_link(user.email, link, settings)
    return {"link": link, "expires_at": expires, "emailed": emailed, "email_problem": problem}


def _email_link(to: str, link: str, settings: Settings) -> tuple[bool, str | None]:
    """Only when SMTP is set up. A failure is told to the admin, who can still copy the link."""
    if not settings.smtp_host or not settings.smtp_from:
        return False, None
    message = EmailMessage()
    message["From"], message["To"], message["Subject"] = settings.smtp_from, to, "Reset your Synoras AI password"
    message.set_content(
        f"An administrator made a link to set a new password:\n\n{link}\n\n"
        f"It works once, for {settings.reset_link_minutes} minutes. If you did not expect it, tell your administrator."
    )
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
            server.starttls()
            if settings.smtp_user:
                server.login(settings.smtp_user, settings.smtp_password.get_secret_value())
            server.send_message(message)
    except (OSError, smtplib.SMTPException) as error:
        logger.warning("Could not email a reset link: %s", type(error).__name__)
        return False, "The email could not be sent. Copy the link and send it yourself."
    return True, None
