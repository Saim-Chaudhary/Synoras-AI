"""The database work of memory: save, compare, confirm, edit, restore, conflicts, recall.

Every function takes the user's id and only touches that user's rows (BR-1, BR-14). A memory
that belongs to somebody else is "not found", exactly like one that does not exist.
`now` is always passed in (see app/core/clock.py), so tests control the time.

Nothing is ever overwritten silently (BR-3, BR-4): a change keeps a row in memory_versions, and
a statement that contradicts a stored memory waits in memory_conflicts for the user's choice.
"""

import logging
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import DateTime, and_, bindparam, case, delete, func, literal, or_, select, update
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.memory import decay, extraction, safety
from app.models.chat import Chat
from app.models.memory import (
    ACTIVE,
    ARCHIVED,
    NEEDS_CHECK,
    Memory,
    MemoryConflict,
    MemoryRecheck,
    MemorySummaryText,
    MemoryVersion,
)
from app.rag import embeddings

logger = logging.getLogger(__name__)

MAX_TEXT_CHARS = 500
MAX_CATEGORY_CHARS = 50
NEIGHBOURS = 3  # stored memories compared with a new statement


class MemoryProblem(Exception):
    """Something the user can be told. kind: not_found, invalid, conflict, secret, full."""

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind
        self.message = message


# ---------- small helpers ----------


def own_memory(db: Session, user_id: int, memory_id: int) -> Memory:
    memory = db.scalar(select(Memory).where(Memory.memory_id == memory_id, Memory.user_id == user_id))
    if memory is None:
        raise MemoryProblem("not_found", "Memory not found")
    return memory


def own_conflict(db: Session, user_id: int, conflict_id: int) -> MemoryConflict:
    conflict = db.scalar(
        select(MemoryConflict).where(MemoryConflict.conflict_id == conflict_id, MemoryConflict.user_id == user_id)
    )
    if conflict is None:
        raise MemoryProblem("not_found", "Conflict not found")
    return conflict


def clean_text(text: str) -> str:
    cleaned = " ".join(text.split())
    if not cleaned:
        raise MemoryProblem("invalid", "The memory text is empty.")
    if len(cleaned) > MAX_TEXT_CHARS:
        raise MemoryProblem("invalid", f"A memory can have at most {MAX_TEXT_CHARS} characters.")
    if safety.secret_in(cleaned):
        raise MemoryProblem("secret", "That looks like a password, key or card number. Synoras does not keep those.")
    return cleaned


def same_category(a: str, b: str) -> bool:
    """Category labels come from a model, so "Preference" and "preferences" must match."""

    def plain(label: str) -> str:
        word = " ".join(label.lower().split())
        return word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word

    return plain(a) == plain(b)


class JudgeBudget:
    """How many more times a model may be asked about the facts of ONE message (decisions A56)."""

    def __init__(self, calls: int):
        self.left = calls

    def take(self) -> bool:
        if self.left <= 0:
            return False
        self.left -= 1
        return True


def _label(category: str) -> str:
    return (" ".join(category.split()).lower() or "other")[:MAX_CATEGORY_CHARS]


def embed_text(text: str, settings: Settings) -> list[float]:
    """Raises EmbeddingError (its message can be shown to the user)."""
    return embeddings.embed_chunks([text], settings)[0]


def live_count(db: Session, user_id: int) -> int:
    return db.scalar(
        select(func.count()).select_from(Memory).where(Memory.user_id == user_id, Memory.status != ARCHIVED)
    ) or 0


def _version(db: Session, memory: Memory, reason: str, now: datetime) -> None:
    db.add(MemoryVersion(memory_id=memory.memory_id, text=memory.text, type=memory.type, changed_at=now, reason=reason))


def effective_confidence(memory: Memory, settings: Settings, now: datetime) -> float:
    return decay.confidence(decay.rates(settings)[memory.type], memory.last_confirmed_at, now)


def check_in_days(memory: Memory, settings: Settings, now: datetime) -> float | None:
    if memory.status == ARCHIVED:
        return None
    return decay.days_until_check(
        decay.rates(settings)[memory.type], memory.last_confirmed_at, now, settings.memory_threshold
    )


# ---------- time: the sweep and the daily job ----------


def sweep(db: Session, settings: Settings, now: datetime, user_id: int | None = None) -> int:
    """Mark every active memory that fell below the threshold as needs_check.

    ONE update statement: the stale memories are found by comparing last_confirmed_at with a
    cutoff per type (decay.cutoffs), not by looping in Python. Called before every read, so the
    app is right even if the daily job never ran. Archived memories are never touched."""
    stale = or_(*[and_(Memory.type == kind, Memory.last_confirmed_at < cut) for kind, cut in decay.cutoffs(settings, now).items()])
    statement = update(Memory).where(Memory.status == ACTIVE, stale).values(status=NEEDS_CHECK)
    if user_id is not None:
        statement = statement.where(Memory.user_id == user_id)
    changed = db.execute(statement.execution_options(synchronize_session="fetch")).rowcount
    db.commit()
    return changed


def daily_sweep(db: Session, settings: Settings, now: datetime) -> tuple[int, int]:
    """The daily job: refresh the stored confidence of every live memory, then mark the stale
    ones. Both are computed from last_confirmed_at, so running it twice changes nothing."""
    rate = case(*[(Memory.type == kind, literal(value)) for kind, value in decay.rates(settings).items()])
    days = func.extract("epoch", bindparam("now", now, type_=DateTime(timezone=True)) - Memory.last_confirmed_at) / decay.SECONDS_PER_DAY
    fresh = func.least(1.0, func.greatest(0.0, func.exp(-rate * func.greatest(days, 0.0))))
    refreshed = db.execute(
        update(Memory).where(Memory.status != ARCHIVED).values(confidence=fresh).execution_options(synchronize_session=False)
    ).rowcount
    marked = sweep(db, settings, now)
    return refreshed, marked


# ---------- create, confirm, edit, restore ----------


def create_memory(
    db: Session,
    user_id: int,
    text: str,
    kind: str,
    category: str,
    settings: Settings,
    now: datetime,
    source_chat_id: int | None = None,
    source_message_id: int | None = None,
    vector: list[float] | None = None,
) -> Memory:
    if live_count(db, user_id) >= settings.memory_max_per_user:
        raise MemoryProblem("full", f"You already have {settings.memory_max_per_user} memories. Delete some first.")
    memory = Memory(
        user_id=user_id, text=text, type=kind, category=_label(category), confidence=1.0,
        last_confirmed_at=now, created_at=now, updated_at=now, status=ACTIVE,
        source_chat_id=source_chat_id, source_message_id=source_message_id,
        embedding=vector if vector is not None else embed_text(text, settings),
    )
    db.add(memory)
    db.flush()
    _version(db, memory, "created", now)
    db.commit()
    return memory


def confirm(db: Session, memory: Memory, now: datetime, reason: str = "confirmed") -> None:
    """The user says it is still true. Resets the clock (confidence 1)."""
    memory.last_confirmed_at = now
    memory.updated_at = now
    memory.confidence = 1.0
    if memory.status == NEEDS_CHECK:
        memory.status = ACTIVE
    _version(db, memory, reason, now)


def confirm_by_user(db: Session, user_id: int, memory_id: int, now: datetime) -> Memory:
    memory = own_memory(db, user_id, memory_id)
    if memory.status == ARCHIVED:
        raise MemoryProblem("conflict", "This memory is archived. Make it active first.")
    confirm(db, memory, now)
    db.commit()
    return memory


def edit(
    db: Session,
    user_id: int,
    memory_id: int,
    settings: Settings,
    now: datetime,
    text: str | None = None,
    kind: str | None = None,
    category: str | None = None,
    status: str | None = None,
) -> Memory:
    memory = own_memory(db, user_id, memory_id)
    if status == ARCHIVED:
        memory.status, memory.updated_at = ARCHIVED, now
        db.commit()
        return memory
    if status == ACTIVE and memory.status == ARCHIVED:
        if live_count(db, user_id) >= settings.memory_max_per_user:
            raise MemoryProblem("full", f"You already have {settings.memory_max_per_user} memories.")
        memory.status = ACTIVE
    new_text = clean_text(text) if text is not None else memory.text
    vector = embed_text(new_text, settings) if new_text != memory.text else None  # before any change
    if vector is not None:
        memory.text, memory.embedding = new_text, vector
    if kind is not None:
        memory.type = kind
    if category is not None:
        memory.category = _label(category)
    if memory.status == ARCHIVED:  # edits to an archived memory do not wake it up
        memory.updated_at = now
        _version(db, memory, "edited", now)
    else:
        confirm(db, memory, now, reason="edited")
    db.commit()
    return memory


def versions(db: Session, user_id: int, memory_id: int) -> list[MemoryVersion]:
    own_memory(db, user_id, memory_id)
    return list(
        db.scalars(
            select(MemoryVersion).where(MemoryVersion.memory_id == memory_id).order_by(MemoryVersion.version_id.desc())
        )
    )


def restore(db: Session, user_id: int, memory_id: int, version_id: int, settings: Settings, now: datetime) -> Memory:
    memory = own_memory(db, user_id, memory_id)
    version = db.scalar(
        select(MemoryVersion).where(MemoryVersion.version_id == version_id, MemoryVersion.memory_id == memory_id)
    )
    if version is None:
        raise MemoryProblem("not_found", "Version not found")
    vector = embed_text(version.text, settings) if version.text != memory.text else None
    if vector is not None:
        memory.text, memory.embedding = version.text, vector
    memory.type = version.type
    if memory.status == ARCHIVED:
        memory.updated_at = now
        _version(db, memory, "restored", now)
    else:
        confirm(db, memory, now, reason="restored")
    db.commit()
    return memory


def delete_memory(db: Session, user_id: int, memory_id: int) -> None:
    memory = own_memory(db, user_id, memory_id)
    db.delete(memory)  # versions, conflicts, re-check rows and message links go with it (CASCADE)
    db.commit()


def delete_all(db: Session, user_id: int) -> int:
    count = db.execute(delete(Memory).where(Memory.user_id == user_id)).rowcount
    db.execute(delete(MemorySummaryText).where(MemorySummaryText.user_id == user_id))  # it says what they said
    db.commit()
    return count


def add_by_hand(db: Session, user_id: int, text: str, kind: str, category: str, settings: Settings, now: datetime) -> Memory:
    cleaned = clean_text(text)
    same = db.scalar(
        select(Memory.memory_id).where(
            Memory.user_id == user_id, Memory.status != ARCHIVED, func.lower(Memory.text) == cleaned.lower()
        )
    )
    if same is not None:
        raise MemoryProblem("conflict", "You already have this memory.")
    return create_memory(db, user_id, cleaned, kind, category, settings, now)


# ---------- list ----------


def _like(text: str) -> str:
    return "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _filtered(query, user_id: int, status: str | None, kind: str | None, search: str | None, category: str | None = None):
    query = query.where(Memory.user_id == user_id)
    if status:
        query = query.where(Memory.status == status)
    if kind:
        query = query.where(Memory.type == kind)
    if category is not None:
        query = query.where(Memory.category == category)
    if search and search.strip():
        pattern = _like(search.strip())
        query = query.where(or_(Memory.text.ilike(pattern, escape="\\"), Memory.category.ilike(pattern, escape="\\")))
    return query


def _order(sort: str | None, settings: Settings) -> list:
    if sort == "newest":
        return [Memory.created_at.desc(), Memory.memory_id.desc()]
    if sort == "oldest":
        return [Memory.created_at.asc(), Memory.memory_id.asc()]
    if sort == "attention":  # those that need a check first, then those that will need one soonest
        lasts = case(
            *[
                (Memory.type == kind, literal(decay.check_after_days(rate, settings.memory_threshold) * decay.SECONDS_PER_DAY))
                for kind, rate in decay.rates(settings).items()
            ]
        )
        due = func.extract("epoch", Memory.last_confirmed_at) + lasts
        return [(Memory.status != NEEDS_CHECK).asc(), due.asc(), Memory.memory_id.asc()]
    return [Memory.updated_at.desc(), Memory.memory_id.desc()]


def list_memories(
    db: Session, user_id: int, settings: Settings, now: datetime,
    status: str | None = None, kind: str | None = None, search: str | None = None,
    category: str | None = None, sort: str | None = None, limit: int | None = None, offset: int = 0,
) -> list[Memory]:
    sweep(db, settings, now, user_id)
    query = _filtered(select(Memory), user_id, status, kind, search, category)
    query = query.order_by(*_order(sort, settings)).offset(offset).limit(limit)
    return list(db.scalars(query))


def categories(
    db: Session, user_id: int, settings: Settings, now: datetime,
    status: str | None = None, kind: str | None = None, search: str | None = None,
) -> list[tuple[str, int]]:
    """(category, number of memories) under the same filters as the list."""
    sweep(db, settings, now, user_id)
    query = _filtered(select(Memory.category, func.count()), user_id, status, kind, search)
    return [(name, count) for name, count in db.execute(query.group_by(Memory.category).order_by(Memory.category))]


def bulk(db: Session, user_id: int, memory_ids: list[int], action: str, now: datetime) -> int:
    """Archive or delete several of MY memories. Ids that are not mine are ignored."""
    mine = and_(Memory.user_id == user_id, Memory.memory_id.in_(memory_ids))
    if action == "delete":
        done = db.execute(delete(Memory).where(mine)).rowcount  # histories and links go with them (CASCADE)
    else:
        done = db.execute(update(Memory).where(mine, Memory.status != ARCHIVED).values(status=ARCHIVED, updated_at=now)).rowcount
    db.commit()
    return done


# ---------- writing memories from a conversation ----------


@dataclass(frozen=True)
class Source:
    chat_id: int | None
    message_id: int | None


def _neighbours(db: Session, user_id: int, vector: list[float]) -> list[tuple[Memory, float]]:
    distance = Memory.embedding.cosine_distance(vector)
    rows = db.execute(
        select(Memory, distance).where(Memory.user_id == user_id, Memory.status != ARCHIVED).order_by(distance).limit(NEIGHBOURS)
    ).all()
    return [(memory, 1.0 - float(dist)) for memory, dist in rows]


def _add_conflict(db: Session, user_id: int, memory: Memory, text: str, kind: str, category: str, source: Source, now: datetime) -> None:
    already = db.scalar(
        select(MemoryConflict.conflict_id).where(
            MemoryConflict.user_id == user_id, MemoryConflict.existing_memory_id == memory.memory_id,
            MemoryConflict.status == "pending", func.lower(MemoryConflict.new_text) == text.lower(),
        )
    )
    if already is None:
        db.add(
            MemoryConflict(
                user_id=user_id, existing_memory_id=memory.memory_id, new_text=text, new_type=kind,
                new_category=_label(category), source_chat_id=source.chat_id, source_message_id=source.message_id,
                status="pending", created_at=now,
            )
        )
        db.commit()


def save_candidate(
    db: Session,
    user_id: int,
    candidate: extraction.Candidate,
    settings: Settings,
    now: datetime,
    source: Source,
    budget: JudgeBudget | None = None,
) -> str:
    """Decide what one candidate fact means. Returns what happened:
    created, confirmed, conflict, or skipped:<why>.

    For each stored memory that is close in meaning, nearest first:
      1. one says "not" or an opposite word and the other does not  -> conflict (no model asked)
         (only from the conflict similarity up: below it the words alone prove nothing)
      2. very similar (restate threshold) and nothing swapped or new  -> the user said it again: confirm
         (a changed name, number or value goes to the judge instead, decisions A69)
      3. similar (conflict threshold)                                 -> a model judges:
           same -> confirm, contradicts or no answer -> conflict, unrelated -> keep looking
      4. a little less similar, but the SAME category (A56)           -> a model judges too:
           "I live in Lahore" and "I moved to Karachi" may not look alike to an embedding.
           same -> confirm, contradicts or no answer -> conflict, unrelated -> keep looking
    The model is asked at most `memory_max_judge_calls_per_message` times for one message
    (`budget`). When it is used up: step 3 becomes a conflict (when unsure, ask the user), and
    step 4 is skipped (nothing shows a conflict, so the fact is a new memory)."""
    budget = budget or JudgeBudget(settings.memory_max_judge_calls_per_message)
    try:
        text = clean_text(candidate.text)
    except MemoryProblem as problem:
        return f"skipped:{problem.kind}"
    if candidate.type not in decay.TYPE_ORDER:
        return "skipped:type"
    vector = embed_text(text, settings)
    for memory, similarity in _neighbours(db, user_id, vector):
        if similarity < settings.memory_same_category_similarity:
            break
        close = similarity >= settings.memory_conflict_similarity
        if not close and not same_category(memory.category, candidate.category):
            continue
        if close and safety.opposite(memory.text, text):
            _add_conflict(db, user_id, memory, text, candidate.type, candidate.category, source, now)
            return "conflict"
        if close and similarity >= settings.memory_restate_similarity and not safety.changes_something(memory.text, text):
            confirm(db, memory, now)
            db.commit()
            return "confirmed"
        if not budget.take():
            logger.info("Memory judge limit reached for this message (%s calls)", settings.memory_max_judge_calls_per_message)
            if close:
                _add_conflict(db, user_id, memory, text, candidate.type, candidate.category, source, now)
                return "conflict"
            continue
        verdict = extraction.ask_verdict(memory.text, text, settings)
        if verdict == "same":
            confirm(db, memory, now)
            db.commit()
            return "confirmed"
        if verdict != "unrelated":  # "contradicts" or no answer
            _add_conflict(db, user_id, memory, text, candidate.type, candidate.category, source, now)
            return "conflict"
    if live_count(db, user_id) >= settings.memory_max_per_user:
        return "skipped:full"
    create_memory(
        db, user_id, text, candidate.type, candidate.category, settings, now,
        source_chat_id=source.chat_id, source_message_id=source.message_id, vector=vector,
    )
    return "created"


# ---------- conflicts ----------


def pending_conflicts(db: Session, user_id: int, status: str = "pending") -> list[tuple[MemoryConflict, Memory]]:
    rows = db.execute(
        select(MemoryConflict, Memory)
        .join(Memory, Memory.memory_id == MemoryConflict.existing_memory_id)
        .where(MemoryConflict.user_id == user_id, MemoryConflict.status == status, Memory.user_id == user_id)
        .order_by(MemoryConflict.conflict_id.desc())
    ).all()
    return [(c, m) for c, m in rows]


def resolve_conflict(
    db: Session, user_id: int, conflict_id: int, resolution: str, settings: Settings, now: datetime
) -> MemoryConflict:
    conflict = own_conflict(db, user_id, conflict_id)
    if conflict.status != "pending":
        raise MemoryProblem("conflict", "This conflict is already resolved.")
    old = own_memory(db, user_id, conflict.existing_memory_id)
    vector = None
    if resolution in ("use_new", "keep_both"):
        vector = embed_text(conflict.new_text, settings)  # may fail: nothing has changed yet
        if resolution == "keep_both" and live_count(db, user_id) >= settings.memory_max_per_user:
            raise MemoryProblem("full", f"You already have {settings.memory_max_per_user} memories.")
    if resolution == "use_new":
        old.text, old.type, old.category, old.embedding = conflict.new_text, conflict.new_type, conflict.new_category, vector
        confirm(db, old, now, reason="conflict_resolved")
    elif resolution == "keep_both":
        confirm(db, old, now)
        created = Memory(
            user_id=user_id, text=conflict.new_text, type=conflict.new_type, category=conflict.new_category,
            confidence=1.0, last_confirmed_at=now, created_at=now, updated_at=now, status=ACTIVE,
            source_chat_id=conflict.source_chat_id, source_message_id=conflict.source_message_id, embedding=vector,
        )
        db.add(created)
        db.flush()
        _version(db, created, "created", now)
    else:  # keep_old: the old memory is confirmed by the user's choice
        confirm(db, old, now)
    conflict.status, conflict.resolution, conflict.resolved_at = "resolved", resolution, now
    db.commit()
    return conflict


# ---------- asking the user "is this still true?" ----------


def recheck(db: Session, user_id: int, chat_id: int, settings: Settings, now: datetime) -> list[Memory]:
    """Memories to ask about in this chat: at most `memory_recheck_per_chat` different ones for the
    whole chat. Asking again (a page reload) returns the same ones that are still unanswered.
    Order: stable before slow before fast, then the lowest confidence first."""
    if db.scalar(select(Chat.chat_id).where(Chat.chat_id == chat_id, Chat.user_id == user_id)) is None:
        raise MemoryProblem("not_found", "Chat not found")
    sweep(db, settings, now, user_id)
    asked = set(db.scalars(select(MemoryRecheck.memory_id).where(MemoryRecheck.chat_id == chat_id)))

    def order(memory: Memory):
        return (decay.TYPE_ORDER[memory.type], effective_confidence(memory, settings, now), memory.memory_id)

    stale = list(db.scalars(select(Memory).where(Memory.user_id == user_id, Memory.status == NEEDS_CHECK)))
    still_open = [m for m in stale if m.memory_id in asked]
    room = settings.memory_recheck_per_chat - len(asked)
    fresh = sorted((m for m in stale if m.memory_id not in asked), key=order)[: max(0, room)]
    for memory in fresh:
        db.add(MemoryRecheck(chat_id=chat_id, memory_id=memory.memory_id, asked_at=now))
    db.commit()
    return sorted(still_open + fresh, key=order)


# ---------- using memories in an answer ----------


def recall(db: Session, user_id: int, question: str, settings: Settings, now: datetime) -> list[Memory]:
    """The memories to give the model: active, above the threshold, closest to the question.
    Nothing when memory is off. No embedding call at all when the user has no active memory."""
    from app.models.user import User  # local import: models import nothing from here

    user = db.get(User, user_id)
    if user is None or not user.auto_memory:
        return []
    sweep(db, settings, now, user_id)
    if not db.scalar(select(func.count()).select_from(Memory).where(Memory.user_id == user_id, Memory.status == ACTIVE)):
        return []
    vector = embeddings.embed_query(question, settings)
    distance = Memory.embedding.cosine_distance(vector)
    rows = db.execute(
        select(Memory, distance).where(Memory.user_id == user_id, Memory.status == ACTIVE).order_by(distance).limit(settings.memory_top_k)
    ).all()
    found = [(m, 1.0 - float(d)) for m, d in rows if effective_confidence(m, settings, now) >= settings.memory_threshold]
    floor = settings.memory_min_relevance
    relevant = [m for m, similarity in found if floor <= 0 or similarity >= floor]
    if found and not relevant:
        logger.info(
            "Memory: %s found but all below the relevance floor %.2f (best %.2f); none added",
            len(found), floor, max(similarity for _, similarity in found),
        )
    return relevant


def memory_block(memories: list[Memory]) -> str:
    lines = "\n".join(f"- {' '.join(m.text.split())}" for m in memories)
    return (
        "What you know about the user (from earlier chats):\n" + lines + "\n"
        "Use this naturally when it helps the answer. Do not mention memory or list these facts "
        "unless the user asks or it clearly helps. They may be out of date: if the user says "
        "something different now, trust the user."
    )


# ---------- counts and what a message produced ----------


def summary(db: Session, user_id: int, settings: Settings, now: datetime) -> dict[str, int]:
    """The numbers for the Memory page header and the sidebar badge."""
    sweep(db, settings, now, user_id)
    counts = dict(db.execute(select(Memory.status, func.count()).where(Memory.user_id == user_id).group_by(Memory.status)).all())
    pending = db.scalar(
        select(func.count()).select_from(MemoryConflict).where(MemoryConflict.user_id == user_id, MemoryConflict.status == "pending")
    )
    return {
        "active": counts.get(ACTIVE, 0),
        "needs_check": counts.get(NEEDS_CHECK, 0),
        "archived": counts.get(ARCHIVED, 0),
        "pending_conflicts": pending or 0,
    }


def activity(db: Session, user_id: int, chat_id: int, message_id: int) -> tuple[list[Memory], list[MemoryConflict]]:
    """What the background job made from one user message: new memories and pending conflicts.
    Both are filtered by the user, so a chat or message of somebody else gives nothing."""
    saved = list(
        db.scalars(
            select(Memory)
            .where(Memory.user_id == user_id, Memory.source_chat_id == chat_id, Memory.source_message_id == message_id)
            .order_by(Memory.memory_id)
        )
    )
    conflicts = list(
        db.scalars(
            select(MemoryConflict)
            .where(
                MemoryConflict.user_id == user_id, MemoryConflict.source_chat_id == chat_id,
                MemoryConflict.source_message_id == message_id, MemoryConflict.status == "pending",
            )
            .order_by(MemoryConflict.conflict_id)
        )
    )
    return saved, conflicts
