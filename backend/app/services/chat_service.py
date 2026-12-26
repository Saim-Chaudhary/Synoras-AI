"""Chats and messages: the database work behind /chats (SRS FR-3, FR-4; SDD 5.2).

Every function takes the user's id and only ever touches that user's own chats (BR-1).
A chat that exists but belongs to somebody else is reported as "not found", exactly like a
chat that does not exist, so nobody can find out which chat ids are in use.
"""

from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import and_, delete, exists, or_, select
from sqlalchemy.orm import Session

from app.agents.service import summaries_for_messages
from app.core.config import Settings, get_settings
from app.models.chat import DEFAULT_TITLE, Chat, Message, Subtask
from app.models.memory import Memory, MessageMemory
from app.models.project import Project
from app.models.retrieval import MessageRetrieval
from app.models.web import MessageExtra
from app.schemas.chat import MessageOut, RetrievalOut, RoutingOut, UsedMemoryOut
from app.schemas.web import PlanOut, WebOut
from app.rag.citations import clean_citations
from app.services import project_context

# How much of the conversation is sent to the model as context (FR-3). Free plans are small
# (Groq: 8K tokens a minute), so the history is capped by message count AND by size.
HISTORY_MAX_MESSAGES = 20
HISTORY_MAX_CHARS = 8000  # about 2000 tokens

SYSTEM_PROMPT = (
    "You are Synoras AI, a helpful and honest assistant. Answer clearly and concisely. "
    "Use Markdown for formatting, and put code in fenced code blocks with the language name. "
    "Never put commands or code in a table: for step-by-step guides use a numbered list, each step a short "
    "sentence with its own fenced code block; use tables only for short text comparisons. "
    "If the user asks about themselves (such as their name, where they live or what they are "
    "working on) and the answer is not in this chat or in what you are told you know about them, say you do not know and ask "
    "them. Never guess or invent a fact about the user."
)


class ChatError(Exception):
    """kind is one of: not_found, empty_message, nothing_to_do."""

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind
        self.message = message


def now() -> datetime:
    return datetime.now(timezone.utc)


# ---------- chats ----------


def own_chat(db: Session, user_id: int, chat_id: int) -> Chat:
    chat = db.scalar(select(Chat).where(Chat.chat_id == chat_id, Chat.user_id == user_id))
    if chat is None:
        raise ChatError("not_found", "Chat not found")
    return chat


def create_chat(db: Session, user_id: int, title: str | None = None) -> Chat:
    chat = Chat(user_id=user_id, title=title or DEFAULT_TITLE, created_at=now(), updated_at=now())
    db.add(chat)
    db.commit()
    db.refresh(chat)
    return chat


def _like_pattern(text: str) -> str:
    """Make `text` safe to use inside LIKE: a typed % or _ must not act as a wildcard."""
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def list_chats(
    db: Session,
    user_id: int,
    query: str | None = None,
    limit: int = 200,
    include_projects: bool = False,
) -> list[Chat]:
    """The user's chats, the most recently active first. With `query`, only chats whose
    title or any message contains it (capitals do not matter). Chats that belong to a project
    are listed inside their project, so they are left out unless `include_projects` is set."""
    statement = select(Chat).where(Chat.user_id == user_id)
    if not include_projects:
        statement = statement.where(Chat.project_id.is_(None))
    search = (query or "").strip()
    if search:
        pattern = _like_pattern(search)
        in_a_message = exists().where(
            Message.chat_id == Chat.chat_id, Message.text.ilike(pattern, escape="\\")
        )
        statement = statement.where(or_(Chat.title.ilike(pattern, escape="\\"), in_a_message))
    statement = statement.order_by(Chat.pinned.desc(), Chat.updated_at.desc(), Chat.chat_id.desc()).limit(limit)
    return list(db.scalars(statement))


def update_chat(db: Session, user_id: int, chat_id: int, title: str | None, pinned: bool | None) -> Chat:
    """Rename and/or pin. Neither counts as activity, so the chat keeps its date."""
    chat = own_chat(db, user_id, chat_id)
    if title is not None:
        chat.title = title
    if pinned is not None:
        chat.pinned = pinned
    db.commit()
    db.refresh(chat)
    return chat


def delete_chat(db: Session, user_id: int, chat_id: int) -> None:
    chat = own_chat(db, user_id, chat_id)
    db.delete(chat)  # the database removes its messages and routing log rows too (ON DELETE CASCADE)
    db.commit()


# ---------- messages ----------


def chat_messages(db: Session, chat_id: int) -> list[MessageOut]:
    """All messages of a chat, oldest first, each reply with its routing note."""
    rows = db.execute(
        select(Message, Subtask)
        .outerjoin(
            Subtask, and_(Subtask.message_id == Message.message_id, Subtask.kind == "reply")
        )
        .where(Message.chat_id == chat_id)
        .order_by(Message.message_id)
    ).all()
    used = {
        row.message_id: row
        for row in db.scalars(
            select(MessageRetrieval).where(MessageRetrieval.message_id.in_([m.message_id for m, _ in rows]))
        )
    }
    memories: dict[int, list[UsedMemoryOut]] = {}
    for message_id, memory_id, memory_text in db.execute(
        select(MessageMemory.message_id, Memory.memory_id, Memory.text)
        .join(Memory, Memory.memory_id == MessageMemory.memory_id)
        .where(MessageMemory.message_id.in_([m.message_id for m, _ in rows]))
        .order_by(MessageMemory.message_id, Memory.memory_id)
    ):
        memories.setdefault(message_id, []).append(UsedMemoryOut(memory_id=memory_id, text=memory_text))
    tasks = summaries_for_messages(db, [m.message_id for m, _ in rows])
    extras = {
        row.message_id: row
        for row in db.scalars(select(MessageExtra).where(MessageExtra.message_id.in_([m.message_id for m, _ in rows])))
    }
    result = []
    for message, subtask in rows:
        routing = None
        if subtask is not None:
            routing = RoutingOut(
                complexity=subtask.complexity,
                tier=subtask.tier,
                model=subtask.model_used,
                seconds=subtask.response_time,
                estimated_cost_usd=subtask.cost,
                note=subtask.note,
            )
        found = used.get(message.message_id)
        extra = extras.get(message.message_id)
        web = extra.web if extra else None
        text = message.text
        if found is not None:  # also tidies replies saved before numbers were checked
            numbers = {s["number"] for s in found.sources} | {r["number"] for r in (web or {}).get("results", [])}
            text = clean_citations(text, numbers)
        result.append(
            MessageOut(
                message_id=message.message_id,
                sender=message.sender,  # type: ignore[arg-type]
                text=text,
                model_used=message.model_used,
                created_at=message.created_at,
                routing=routing,
                retrieval=retrieval_out(used.get(message.message_id)),
                memories_used=memories.get(message.message_id, []),
                task=tasks.get(message.message_id),
                web=WebOut(**web) if web else None,
                plan=PlanOut(**extra.plan) if extra and extra.plan else None,
            )
        )
    return result


def retrieval_out(row: MessageRetrieval | None) -> RetrievalOut | None:
    if row is None:
        return None
    return RetrievalOut(
        mode=row.mode,
        entity_count=len(row.entity_ids),
        relation_count=len(row.relation_ids),
        sources=row.sources,
    )


@dataclass(frozen=True)
class Turn:
    """Everything the stream needs, as plain values (no database objects), prepared BEFORE the
    stream starts. The user's message is already saved, so it is kept even if no model answers."""

    chat_id: int
    user_id: int
    user_message_id: int
    user_text: str
    prompt: list[dict]  # what is sent to the model: system prompt + recent history
    use_knowledge: bool = False
    collection_id: int | None = None  # scope: only this collection
    document_ids: tuple[int, ...] = ()  # scope: only these documents
    documents_of_project: int | None = None  # scope: the documents of this project
    project_id: int | None = None  # set in a chat that belongs to a project (project tracking, decisions A76)
    task_mode: bool = False  # answer with the multi-agent task (decisions A84)
    use_web: bool = False  # search the web for this message (decisions A93)
    project_data: str = ""  # what a project chat knows about its project (decisions A102)
    uses_project_notes: bool = False


def build_prompt(history: list[tuple[str, str]], project_text: str | None = None) -> list[dict]:
    """history = (sender, text) pairs, oldest first, ending with the new user message.
    project_text is what the model should know about the project, in a project chat (FR-13, A102)."""
    recent = history[-HISTORY_MAX_MESSAGES:]
    # Too long? Drop the oldest messages first, but always keep the newest one.
    while len(recent) > 1 and sum(len(text) for _, text in recent) > HISTORY_MAX_CHARS:
        recent = recent[1:]
    # The model should see a conversation that starts with the user.
    while len(recent) > 1 and recent[0][0] == "assistant":
        recent = recent[1:]
    system = SYSTEM_PROMPT if not project_text else SYSTEM_PROMPT + "\n\n" + project_text
    messages = [{"role": "system", "content": system}]
    messages += [
        {"role": "user" if sender == "user" else "assistant", "content": text}
        for sender, text in recent
    ]
    return messages


def prepare_turn(
    db: Session, user_id: int, chat: Chat, action: str, text: str | None, use_knowledge: bool = False,
    settings: Settings | None = None,
) -> Turn:
    """Do everything that must happen before the answer is streamed, and save it.

    send        saves the new user message
    regenerate  deletes everything after the last user message (the last reply)
    edit        changes the last user message and deletes everything after it
    """
    cleaned = (text or "").strip()

    if action == "send":
        if not cleaned:
            raise ChatError("empty_message", "An empty message is not sent.")
        user_message = Message(chat_id=chat.chat_id, sender="user", text=cleaned)
        db.add(user_message)
        db.flush()
    else:
        user_message = db.scalar(
            select(Message)
            .where(Message.chat_id == chat.chat_id, Message.sender == "user")
            .order_by(Message.message_id.desc())
            .limit(1)
        )
        if user_message is None:
            raise ChatError("nothing_to_do", "There is no message to answer in this chat yet.")
        if action == "edit":
            if not cleaned:
                raise ChatError("empty_message", "An empty message is not sent.")
            user_message.text = cleaned
        db.execute(
            delete(Message).where(
                Message.chat_id == chat.chat_id, Message.message_id > user_message.message_id
            )
        )

    chat.updated_at = now()
    db.flush()

    newest_first = db.execute(
        select(Message.sender, Message.text)
        .where(Message.chat_id == chat.chat_id)
        .order_by(Message.message_id.desc())
        .limit(HISTORY_MAX_MESSAGES)
    ).all()
    history = [(sender, body) for sender, body in reversed(newest_first)]
    project = db.get(Project, chat.project_id) if chat.project_id is not None else None
    # read only for a chat of a project, and only that project (the chat is the user's: own_chat)
    context = project_context.build(db, project, chat.chat_id, settings or get_settings(), user_message.text) if project else None
    turn = Turn(
        chat_id=chat.chat_id,
        user_id=user_id,
        user_message_id=user_message.message_id,
        user_text=user_message.text,
        use_knowledge=use_knowledge,
        project_id=chat.project_id,
        prompt=build_prompt(history, context.system if context else None),
        project_data=context.data if context else "",
        uses_project_notes=context.uses_notes if context else False,
    )
    db.commit()  # keep the user's message even if the model cannot answer (FR-3)
    return turn
