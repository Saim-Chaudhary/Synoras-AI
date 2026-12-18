"""When a project chat is read (decisions A73).

After every reply in a chat that belongs to a project, `start()` makes sure ONE delayed job is waiting
for this chat. When it fires, analysis.run() checks that the chat has been quiet for a few minutes and
has enough new messages; if people are still talking it asks to run again a little later. So the model
is not called after every message, and a long chat is read in big pieces, not in many small ones.

Never raises and never waits: the chat stream calls this and goes on.
"""

import logging
import threading
from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core import clock
from app.core.config import Settings
from app.models.chat import Chat
from app.models.project import Project
from app.models.tracking import ProjectChatDigest
from app.tracking import analysis

logger = logging.getLogger(__name__)

SessionFactory = Callable[[], AbstractContextManager[Session]]
MARGIN_SECONDS = 5


def run_in_background(job: Callable[[], None]) -> threading.Thread:
    """Run a job in its own thread. (Tests replace this to run the job at once.)"""
    thread = threading.Thread(target=job, name="tracking-queue", daemon=True)
    thread.start()
    return thread


def enqueue(project_id: int, chat_id: int, countdown: float) -> None:
    """Put the delayed job in Redis. (Tests replace this with a recorder.)"""
    from app.workers import tasks  # imported here: tasks imports this module

    tasks.tracking_analyse_task.apply_async(args=[project_id, chat_id, False], countdown=countdown, retry=False)


def start(session_factory: SessionFactory, settings: Settings, user_id: int, chat_id: int) -> None:
    if analysis.tier_for(settings) is None:
        return

    def job() -> None:
        try:
            wait = settings.project_tracking_quiet_minutes * 60 + MARGIN_SECONDS
            with session_factory() as db:
                chat = db.scalar(select(Chat).where(Chat.chat_id == chat_id, Chat.user_id == user_id))
                project = db.get(Project, chat.project_id) if chat is not None and chat.project_id is not None else None
                if project is None or not project.tracking_enabled:
                    return
                db.execute(insert(ProjectChatDigest).values(chat_id=chat_id, project_id=project.project_id).on_conflict_do_nothing())
                row = db.get(ProjectChatDigest, chat_id)
                now = clock.now()
                if row.queued_at is not None and now - row.queued_at < timedelta(seconds=wait + 60):
                    return  # one job is already waiting for this chat
                row.queued_at = now
                project_id = project.project_id
                db.commit()
            enqueue(project_id, chat_id, wait)
        except Exception:
            logger.warning("Could not queue project tracking for chat %s", chat_id, exc_info=True)

    try:
        run_in_background(job)
    except Exception:
        logger.warning("Could not start project tracking for chat %s", chat_id, exc_info=True)
