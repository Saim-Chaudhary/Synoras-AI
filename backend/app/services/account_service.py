"""The Account page: counts for "Your data" and deleting the whole account (decisions A81, A82).

This file decides; it knows nothing about HTTP.
"""

import logging
import shutil

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.admin import service as admin_service
from app.core.config import Settings
from app.models.chat import Chat
from app.models.document import Document
from app.models.memory import Memory
from app.models.project import Project
from app.models.user import User
from app.schemas.auth import AccountOverview
from app.services.auth_service import AuthError, check_own_password

logger = logging.getLogger(__name__)


def overview(db: Session, user: User) -> AccountOverview:
    """Four cheap COUNT queries, all filtered by the user (BR-1)."""

    def count(column, *conditions) -> int:
        return db.scalar(select(func.count()).select_from(column.class_).where(column == user.user_id, *conditions)) or 0

    return AccountOverview(
        chats=count(Chat.user_id),
        documents=count(Document.user_id),
        memories=count(Memory.user_id, Memory.status != "archived"),
        projects=count(Project.user_id),
        memory_enabled=user.auto_memory,
    )


def delete_account(db: Session, user: User, password: str, settings: Settings) -> None:
    """Check the password (a wrong one counts like a wrong login), then delete the user.

    Every table that belongs to a user points at `users` with ON DELETE CASCADE (chats take their
    messages, documents their chunks and graph links, projects their tasks and notes, ...), so
    deleting this one row removes all of it, and nothing can be left half done: it is one
    transaction. Only the uploaded files are outside the database; they go afterwards."""
    check_own_password(db, user, password)
    if admin_service.is_last_active_admin(db, user):
        db.rollback()
        raise AuthError("last_admin", "You are the only administrator. Make another one first.")
    user_id = user.user_id
    db.delete(user)
    db.commit()
    _remove_uploads(user_id, settings)


def _remove_uploads(user_id: int, settings: Settings) -> None:
    root = settings.upload_dir.resolve()
    folder = (root / str(user_id)).resolve()
    if folder.parent != root:  # never delete anything but "uploads/<this user's id>"
        return
    try:
        shutil.rmtree(folder, ignore_errors=False)
    except FileNotFoundError:
        pass  # the user never uploaded anything
    except OSError:  # Windows: the worker may still hold a file open
        logger.warning("Could not delete the uploaded files of a deleted account", exc_info=True)
