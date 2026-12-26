"""Gives a new chat a short title from its first message, in the background.

Why in the background: the title needs its own model call, which can take a long time on the
local model. If the reply stream waited for it, the Stop button would stay on screen. So the
stream only STARTS this job and ends. The browser asks for the chat again a moment later and
shows the new title when it is there; until then it shows the old one.
"""

import logging
import threading
from collections.abc import Callable
from contextlib import AbstractContextManager

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.chat import DEFAULT_TITLE, Chat, Message, Subtask
from app.routing.router import call_with_fallback, tiers_from
from app.routing.types import ModelCallError, Tier
from app.services.chat_service import Turn
from app.services.routing_note import routing_note

logger = logging.getLogger(__name__)

SessionFactory = Callable[[], AbstractContextManager[Session]]

TITLE_MAX_LENGTH = 60
TITLE_PROMPT = (
    "Write a short title for a chat that starts with the message below. "
    "Use at most 6 words, no quotes and no full stop at the end. "
    "Reply with the title only.\n\nMessage:\n{text}"
)


def run_in_background(job: Callable[[], None]) -> threading.Thread:
    """Run a job in its own thread. (Tests replace this to decide when the job runs.)"""
    thread = threading.Thread(target=job, name="chat-title", daemon=True)
    thread.start()
    return thread


def start_title_job(session_factory: SessionFactory, turn: Turn, settings: Settings, reply_id: int) -> None:
    def job() -> None:
        try:
            make_title(session_factory, turn, settings, reply_id)
        except Exception:  # nobody is waiting for this thread, so a failure is only logged
            logger.exception("Could not write the title of chat %s", turn.chat_id)

    run_in_background(job)


def _clean_title(text: str) -> str:
    first_line = text.strip().splitlines()[0] if text.strip() else ""
    title = first_line.strip().strip("\"'`*# ").rstrip(".")
    return title[:TITLE_MAX_LENGTH].strip()


def _fallback_title(user_text: str) -> str:
    text = " ".join(user_text.split())
    return text if len(text) <= 40 else text[:39].rstrip() + "…"


def make_title(session_factory: SessionFactory, turn: Turn, settings: Settings, reply_id: int) -> None:
    """Title a chat from its first message, using the Low tier (or the next tier up if it is
    unavailable). Does nothing when the chat already has its own title."""
    with session_factory() as db:
        chat = db.get(Chat, turn.chat_id)
        user_messages = db.scalar(
            select(func.count()).select_from(Message).where(
                Message.chat_id == turn.chat_id, Message.sender == "user"
            )
        )
        if chat is None or chat.title != DEFAULT_TITLE or user_messages != 1:
            return  # renamed already, or not the first message

    title = ""
    try:
        result, failures = call_with_fallback(
            tiers_from(Tier.LOCAL), TITLE_PROMPT.format(text=turn.user_text[:1000]), settings
        )
        title = _clean_title(result.text)
        with session_factory() as db:
            # The reply may be gone already: regenerated, or run again as a task, while the title was written.
            if db.get(Message, reply_id) is not None:
                db.add(
                    Subtask(
                        message_id=reply_id,
                        kind="title",
                        description="Generate a chat title",
                        complexity="Low",
                        tier=result.tier.value,
                        model_used=result.model,
                        response_time=result.seconds,
                        cost=result.estimated_cost_usd,
                        tokens_in=result.tokens_in,
                        tokens_out=result.tokens_out,
                        note=routing_note(Tier.LOCAL, result.tier, failures),
                    )
                )
                db.commit()
    except ModelCallError as error:
        logger.info("Chat title: no model could write it (%s)", error.message)

    with session_factory() as db:
        chat = db.get(Chat, turn.chat_id)
        if chat is None or chat.title != DEFAULT_TITLE:
            return  # deleted, or the user renamed it while the title was being written
        chat.title = title or _fallback_title(turn.user_text)
        db.commit()
