"""Answering one message: classify, route, stream the reply, save it, log it (SRS FR-3, FR-20 to FR-22).

stream_reply() is a generator. FastAPI sends every event it yields to the browser as a
Server-Sent Event. In order, a normal answer sends:

    start      the message was classified: complexity, planned tier
    fallback   (only if a tier could not answer) which tier failed and which is tried next
    token      one piece of the reply text, as many times as the model writes pieces
    done       the reply is saved: message id, tier used, time, tokens, estimated cost
    error      instead of done, if no model could answer

If the user has memories that fit the message (decisions A51), `memories_used` comes right after
`start`: the ids and texts that were added to the system prompt. It is only sent when there are some.

In a chat that belongs to a project with accepted project notes (decisions A76), `project_state_used`
comes next: the project state was added to the system prompt (nothing is sent when there is none).

With the knowledge base on (decisions A38), after `start` there are also the retrieval steps
(SDD Table 4.2.1): retrieval_started, entities_found, graph_expanded, chunks_collected; and
`sources` after the last token, before `done`.

A new chat also gets a short title. It is written AFTER the reply, in its own background thread
(services/title_service.py), so the stream ends at "done" and never waits for it.

Two rules shape the code (decisions A24):
  * Before the first token we may still switch to the next tier up (or, for a provider that is
    not configured, down: router.next_tier, decisions A39). After it we may not: the user
    has already read the text, so a failure then keeps the partial reply and says so.
  * The stream opens its OWN database session. The request's session can already be closed by
    the time a stopped stream runs its clean-up.
"""

import logging
import threading
from collections.abc import Iterator
from dataclasses import dataclass, field, replace

from fastapi.sse import ServerSentEvent

from app.agents.suggest import suggest_task
from app.core.config import Settings
from app.memory import service as memory_service
from app.models.chat import Chat, Message, Subtask
from app.models.project import Project
from app.models.retrieval import MessageRetrieval
from app.rag import retrieval
from app.tracking import scheduler as tracking_scheduler
from app.tracking import state as tracking_state
from app.rag.embeddings import EmbeddingError
from app.routing.classifier import Rating, rate
from app.routing.model_client import ModelResult, StreamedReply, model_name_for
from app.routing.router import next_tier
from app.routing.types import TIER_FOR_COMPLEXITY, ModelCallError, Tier
from app.services import title_service
from app.services.chat_service import Turn, now
from app.services.chat_stream_types import SessionFactory
from app.services.graph_service import Scope
from app.services.routing_note import routing_note

logger = logging.getLogger(__name__)

SUBTASK_DESCRIPTION_LENGTH = 500


def _event(name: str, **data) -> ServerSentEvent:
    return ServerSentEvent(data=data, event=name)


@dataclass
class StreamState:
    """What the clean-up needs to know, even if the stream was cut off.

    Two places may try to save the reply (the stream itself, and the clean-up the endpoint runs
    when the browser disconnects), so `claim()` lets exactly one of them do it."""

    reply: StreamedReply | None = None
    rating: Rating | None = None
    planned: Tier | None = None
    saved: bool = False
    failures: list[str] = field(default_factory=list)
    memory_ids: list[int] = field(default_factory=list)  # memories given to the model (message_memories)
    used: dict | None = None  # what retrieval found: {"sources", "entity_ids", "relation_ids"}
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def claim(self) -> bool:
        with self._lock:
            if self.saved:
                return False
            self.saved = True
            return True


def _failure_message(failures: list[str]) -> str:
    if len(failures) == 1:
        return failures[0].split(": ", 1)[1]
    return "No model could answer. " + " | ".join(failures)


def source_list(used: dict, answer: str) -> list[dict]:
    cited = retrieval.cited_numbers(answer)
    return [
        {
            "number": s.number,
            "document_id": s.document_id,
            "chunk_id": s.chunk_id,
            "file_name": s.file_name,
            "page_no": s.page_no,
            "cited": s.number in cited,
        }
        for s in used["sources"]
    ]


def clean_answer(used: dict, answer: str) -> str:
    """Remove source numbers that point to nothing."""
    return retrieval.clean_citations(answer, {s.number for s in used["sources"]})


def retrieval_mode(used: dict) -> str:
    if not used["sources"]:
        return "none"
    return "graph" if used["entity_ids"] else "similarity"


def _save_reply(
    session_factory: SessionFactory,
    turn: Turn,
    rating: Rating,
    planned: Tier,
    result: ModelResult,
    failures: list[str],
    extra_note: str | None = None,
    used: dict | None = None,
    memory_ids: list[int] | None = None,
) -> int:
    """Save the reply as an assistant message and its routing row. Returns the message id."""
    text = result.text if used is None else clean_answer(used, result.text)
    with session_factory() as db:
        message = Message(chat_id=turn.chat_id, sender="assistant", text=text, model_used=result.model)
        db.add(message)
        db.flush()
        db.add(
            Subtask(
                message_id=message.message_id,
                kind="reply",
                description=turn.user_text[:SUBTASK_DESCRIPTION_LENGTH],
                complexity=rating.level.value,
                tier=result.tier.value,
                model_used=result.model,
                response_time=result.seconds,
                cost=result.estimated_cost_usd,
                note=routing_note(planned, result.tier, failures, extra_note, result.usage_estimated),
            )
        )
        if used is not None:
            db.add(
                MessageRetrieval(
                    message_id=message.message_id,
                    mode=retrieval_mode(used),
                    sources=source_list(used, result.text),
                    entity_ids=used["entity_ids"],
                    relation_ids=used["relation_ids"],
                    seed_ids=used["seed_ids"],
                )
            )
        if memory_ids:
            memory_service.link_to_reply(db, message.message_id, memory_ids)
        chat = db.get(Chat, turn.chat_id)
        if chat is not None:
            chat.updated_at = now()
        db.commit()
        return message.message_id


def after_reply(turn: Turn, settings: Settings, session_factory: SessionFactory, message_id: int) -> None:
    """The background jobs that follow a saved reply (the same after a task, decisions A89)."""
    title_service.start_title_job(session_factory, turn, settings, message_id)
    memory_service.start_extraction(session_factory, settings, turn.user_id, turn.chat_id, turn.user_message_id)
    if turn.project_id is not None:
        tracking_scheduler.start(session_factory, settings, turn.user_id, turn.chat_id)


def save_unfinished(turn: Turn, session_factory: SessionFactory, state: StreamState) -> None:
    """The stream ended without a saved reply: the user pressed Stop, or the connection broke.
    Keep what they already saw. Safe to call more than once: only the first call saves."""
    reply = state.reply
    if reply is None or state.rating is None or state.planned is None or not reply.text.strip():
        return
    if not state.claim():
        return
    try:
        _save_reply(
            session_factory,
            turn,
            state.rating,
            state.planned,
            reply.partial_result(),
            state.failures,
            "Stopped before the reply was finished.",
            state.used,
            state.memory_ids,
        )
    except Exception:
        logger.exception("Could not save the partial reply of chat %s", turn.chat_id)


def stream_reply(
    turn: Turn, settings: Settings, session_factory: SessionFactory, state: StreamState | None = None
) -> Iterator[ServerSentEvent]:
    rating = rate(turn.user_text)
    planned = TIER_FOR_COMPLEXITY[rating.level]
    state = state or StreamState()
    state.rating, state.planned = rating, planned
    try:
        yield _event(
            "start",
            chat_id=turn.chat_id,
            user_message_id=turn.user_message_id,
            complexity=rating.level.value,
            uncertain=rating.uncertain,
            reason=rating.reason,
            planned_tier=planned.value,
            suggest_task=suggest_task(rating, turn.user_text),
        )
        turn, used_memories = _recall(turn, settings, session_factory, state)
        if used_memories:
            yield _event("memories_used", memories=used_memories)
        turn, used_project = _project_state(turn, settings, session_factory)
        if used_project:
            yield _event("project_state_used", project_id=turn.project_id)
        if turn.use_knowledge:
            try:
                turn = yield from _retrieve(turn, settings, session_factory, state)
            except EmbeddingError as error:
                state.claim()  # nothing to save
                yield _event("error", kind="retrieval", message=str(error), partial_saved=False)
                return
        yield from _answer(turn, settings, session_factory, rating, planned, state)
    except Exception:
        # A bug must never crash the stream: the user gets a message and can retry.
        logger.exception("Unexpected error while answering chat %s", turn.chat_id)
        yield _event(
            "error",
            kind="internal",
            message="Something went wrong on the server. Your message is saved: try again.",
            partial_saved=False,
        )
    finally:
        # Also run by the endpoint when the browser disconnects (the generator may be closed late).
        save_unfinished(turn, session_factory, state)


def _recall(turn: Turn, settings: Settings, session_factory: SessionFactory, state: StreamState):
    """Add what we know about the user to the system prompt (decisions A51). Never fails."""
    used, block = memory_service.recall_for_chat(session_factory, settings, turn.user_id, turn.user_text)
    if not used:
        return turn, []
    state.memory_ids = [item["memory_id"] for item in used]
    system, *history = turn.prompt
    return replace(turn, prompt=[{**system, "content": system["content"] + "\n\n" + block}, *history]), used


def _project_state(turn: Turn, settings: Settings, session_factory: SessionFactory):
    """Add the project state to the system prompt of a chat that belongs to a project (decisions A76).
    Only that project's own chats get it. Never fails and never calls a model."""
    if turn.project_id is None:
        return turn, False
    try:
        with session_factory() as db:
            project = db.get(Project, turn.project_id)
            block = tracking_state.prompt_block(db, project, settings) if project is not None else ""
    except Exception:
        logger.warning("Could not read the project state of project %s; answering without it", turn.project_id, exc_info=True)
        return turn, False
    if not block:
        return turn, False
    system, *history = turn.prompt
    return replace(turn, prompt=[{**system, "content": system["content"] + "\n\n" + block}, *history]), True


def _retrieve(turn: Turn, settings: Settings, session_factory: SessionFactory, state: StreamState):
    """Run the retrieval graph, tell the browser after each step, and return the turn with the
    sources added to the system prompt."""
    found: dict = {}
    scope = Scope(collection_id=turn.collection_id, document_ids=turn.document_ids)
    for step, values in retrieval.retrieve(turn.user_id, turn.user_text, session_factory, settings, scope):
        found.update(values)
        if step == "embed":
            yield _event("retrieval_started", knowledge_base="personal", graph_ready=values["graph_ready"])
        elif step == "entities":
            yield _event("entities_found", entities=values["seeds"])
        elif step == "expand":
            yield _event("graph_expanded", entities=values["entities"], relations=values["relations"])
        else:
            yield _event(
                "chunks_collected",
                chunks=[
                    {"chunk_id": s.chunk_id, "document_id": s.document_id, "file_name": s.file_name, "page_no": s.page_no}
                    for s in values["sources"]
                ],
            )
    state.used = {
        "sources": found["sources"],
        "entity_ids": [e["entity_id"] for e in found["entities"]],
        "relation_ids": [r["relation_id"] for r in found["relations"]],
        "seed_ids": [e["entity_id"] for e in found["seeds"]],
    }
    system, *history = turn.prompt
    knowledge = retrieval.knowledge_prompt(found["sources"], found["relations"])
    return replace(turn, prompt=[{**system, "content": system["content"] + "\n\n" + knowledge}, *history])


def _answer(
    turn: Turn,
    settings: Settings,
    session_factory: SessionFactory,
    rating: Rating,
    planned: Tier,
    state: StreamState,
) -> Iterator[ServerSentEvent]:
    tier: Tier | None = planned
    tried: list[Tier] = []
    while tier is not None:
        tried.append(tier)
        reply = StreamedReply(tier, turn.prompt, settings)
        state.reply = reply
        try:
            for piece in reply:
                yield _event("token", text=piece)
        except ModelCallError as error:
            if reply.text.strip():
                # Text is already on the user's screen, so we cannot switch to another tier.
                if not state.claim():
                    return
                message_id = _save_reply(
                    session_factory, turn, rating, planned, reply.partial_result(), state.failures,
                    f"Interrupted: {error.message}",
                    state.used,
                    state.memory_ids,
                )
                yield _event(
                    "error",
                    kind=error.kind,
                    message=f"The reply was interrupted: {error.message}",
                    partial_saved=True,
                    message_id=message_id,
                )
                return
            state.failures.append(f"{tier.value}: {error.message}")
            state.reply = None
            following = next_tier(tier, error.kind, tried)
            if following is not None:
                yield _event("fallback", from_tier=tier.value, to_tier=following.value, reason=error.message)
                tier = following
                continue
            state.claim()  # nothing to save: no model answered
            yield _event(
                "error", kind=error.kind, message=_failure_message(state.failures), partial_saved=False
            )
            return

        result = reply.result
        assert result is not None
        if not state.claim():
            return  # the clean-up already saved the partial reply
        message_id = _save_reply(
            session_factory, turn, rating, planned, result, state.failures, used=state.used, memory_ids=state.memory_ids
        )
        # Started before "done" is sent, so it still happens if the browser leaves right away.
        after_reply(turn, settings, session_factory, message_id)
        if state.used is not None:
            yield _event(
                "sources",
                text=clean_answer(state.used, result.text),  # replaces what was streamed
                mode=retrieval_mode(state.used),
                sources=source_list(state.used, result.text),
                entity_count=len(state.used["entity_ids"]),
                relation_count=len(state.used["relation_ids"]),
            )
        yield _event(
            "done",
            message_id=message_id,
            model=result.model,
            tier=result.tier.value,
            planned_tier=planned.value,
            fallback_used=bool(state.failures),
            fallback_reason=" | ".join(state.failures) or None,
            complexity=rating.level.value,
            seconds=result.seconds,
            tokens_in=result.tokens_in,
            tokens_out=result.tokens_out,
            estimated_cost_usd=result.estimated_cost_usd,
            actual_cost_usd=result.actual_cost_usd,
            usage_estimated=result.usage_estimated,
        )
        return
