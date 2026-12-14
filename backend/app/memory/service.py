"""Memory in the life of a chat: collecting after a reply, and recalling before one.

Collecting (decisions A49): after a reply is saved the stream only STARTS a background job and
moves on. The job asks the Celery worker to read the user's message. Whatever goes wrong
(Redis down, no model, bad answer) is logged and ignored: the chat never feels it.
"""

import logging
import threading
from collections.abc import Callable
from contextlib import AbstractContextManager

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import clock
from app.core.config import Settings
from app.memory import extraction, profile, safety, store
from app.models.chat import Chat, Message
from app.models.memory import MessageMemory
from app.models.user import User

logger = logging.getLogger(__name__)

SessionFactory = Callable[[], AbstractContextManager[Session]]
MAX_CANDIDATES = 5  # facts kept from one message
MAX_CHARS_PER_MESSAGE = 1500


def run_in_background(job: Callable[[], None]) -> threading.Thread:
    """Run a job in its own thread. (Tests replace this to run the job at once.)"""
    thread = threading.Thread(target=job, name="memory-queue", daemon=True)
    thread.start()
    return thread


def enqueue(user_id: int, chat_id: int, user_message_id: int) -> None:
    """Put the extraction job in Redis. (Tests replace this with a recorder.)"""
    from app.workers import tasks  # imported here: tasks imports this module

    tasks.extract_memories_task.apply_async(args=[user_id, chat_id, user_message_id], retry=False)


def enabled(session_factory: SessionFactory, user_id: int) -> bool:
    with session_factory() as db:
        user = db.get(User, user_id)
        return bool(user is not None and user.auto_memory)


def start_extraction(session_factory: SessionFactory, settings: Settings, user_id: int, chat_id: int, message_id: int) -> None:
    """Never raises and never waits: the stream calls this and goes on."""
    if extraction.tier_for(settings) is None:
        return

    def job() -> None:
        try:
            if enabled(session_factory, user_id):
                enqueue(user_id, chat_id, message_id)
        except Exception:
            logger.warning("Could not queue the memory job of chat %s", chat_id, exc_info=True)

    try:
        run_in_background(job)
    except Exception:
        logger.warning("Could not start the memory job of chat %s", chat_id, exc_info=True)


def run_extraction(session_factory: SessionFactory, settings: Settings, user_id: int, chat_id: int, user_message_id: int) -> str:
    """The job itself (runs in the Celery worker). Returns a short word about what happened."""
    try:
        return _extract(session_factory, settings, user_id, chat_id, user_message_id)
    except Exception:
        logger.warning("Memory extraction failed for chat %s", chat_id, exc_info=True)
        return "failed"


def _extract(session_factory: SessionFactory, settings: Settings, user_id: int, chat_id: int, user_message_id: int) -> str:
    if extraction.tier_for(settings) is None:
        return "no_provider"
    with session_factory() as db:
        user = db.get(User, user_id)
        if user is None or not user.auto_memory:
            return "off"
        chat = db.scalar(select(Chat).where(Chat.chat_id == chat_id, Chat.user_id == user_id))
        message = db.get(Message, user_message_id)
        if chat is None or message is None or message.chat_id != chat_id or message.sender != "user":
            return "gone"
        # Before anything goes to a model: a message with a secret is not even read (decisions A49).
        if safety.secret_in(message.text):
            return "secret"
        earlier = db.execute(
            select(Message.sender, Message.text)
            .where(Message.chat_id == chat_id, Message.message_id < message.message_id)
            .order_by(Message.message_id.desc())
            .limit(settings.memory_context_messages)
        ).all()
        context = [(s, t[:MAX_CHARS_PER_MESSAGE]) for s, t in reversed(earlier) if not safety.secret_in(t)]
        context.append(("user", message.text[:MAX_CHARS_PER_MESSAGE]))
        candidates = extraction.ask_candidates(context, settings)
        now = clock.now()
        source = store.Source(chat_id, user_message_id)
        budget = store.JudgeBudget(settings.memory_max_judge_calls_per_message)  # one budget for the whole message
        outcomes = [store.save_candidate(db, user_id, c, settings, now, source, budget) for c in candidates[:MAX_CANDIDATES]]
        if {"created", "confirmed"} & set(outcomes):
            profile.request(db, user_id, settings, now)
        return ",".join(outcomes) or "nothing"


def recall_for_chat(session_factory: SessionFactory, settings: Settings, user_id: int, question: str):
    """(memory ids and texts, text for the system prompt). Empty when memory is off, when there is
    nothing to use, or when anything fails: a chat answer never waits on or breaks because of memory."""
    try:
        with session_factory() as db:
            found = store.recall(db, user_id, question, settings, clock.now())
            return [{"memory_id": m.memory_id, "text": m.text} for m in found], (store.memory_block(found) if found else "")
    except Exception:
        logger.warning("Could not recall memories for user %s; answering without them", user_id, exc_info=True)
        return [], ""


def link_to_reply(db: Session, message_id: int, memory_ids: list[int]) -> None:
    for memory_id in dict.fromkeys(memory_ids):
        db.add(MessageMemory(message_id=message_id, memory_id=memory_id))
