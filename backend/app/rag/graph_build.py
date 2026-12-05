"""Builds the knowledge graph of one document, as a LangGraph graph (FR-27; SDD 6.8; decisions A36).

    plan  ->  extract one batch  ->  (more batches?) -> extract ... -> finish

  * Only chunks without `extracted_at` are read, and each chunk is saved in its own transaction,
    so a run can stop at any moment and a later run continues where it stopped.
  * A rate limit: wait and try again with longer waits; if it still refuses, PAUSE (the job is
    queued again later by app/workers/tasks.py).
  * A batch with a bad answer is tried again, then split into single chunks. A chunk that still
    fails is written to the log and skipped; the others carry on.
  * The document itself stays Indexed whatever happens here; only graph_status changes.
"""

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy import select, update

from app.core.config import Settings
from app.db.locks import lock_knowledge_base
from app.models.document import INDEXED, Document, DocumentChunk
from app.models.graph import GraphExtractionLog
from app.rag import extraction_llm, graph_store
from app.rag.embeddings import EmbeddingError, embed_chunks
from app.rag.extraction_llm import BadAnswer, Entity, Extraction, Relation
from app.routing.classifier import rate
from app.routing.router import next_tier
from app.routing.types import TIER_FOR_COMPLEXITY, Complexity, ModelCallError, Tier
from app.services.chat_stream_types import SessionFactory

logger = logging.getLogger(__name__)

PENDING, EXTRACTING, READY, FAILED = "Pending", "Extracting", "Ready", "Failed"

# What a run ended with.
DONE, PAUSED, STOPPED = "done", "paused", "stopped"

MAX_BATCH_ATTEMPTS = 2  # tries for a bad answer before the batch is split or given up
LONGEST_WAIT_SECONDS = 60  # a provider asking for more than this means: pause the whole job
# Short sentences for the page. The full technical text goes to the extraction log and the worker log.
PAUSE_REASON = "Rate limit reached. It will continue by itself."
PIECE_REASONS = {
    extraction_llm.FORMAT: "the model's answer had the wrong format",
    extraction_llm.OTHER: "the model service reported an error",
}


def stop_reason(error: ModelCallError) -> str:
    if error.kind in {"not_configured", "auth", "model_not_found"}:
        return f"Setup problem: {error.message}"  # our own short text, it says what to fix
    if error.kind in {"unreachable", "server_error", "unavailable"}:
        return "Could not reach the model service. Press Retry graph."
    return "Something else went wrong with the model service. Press Retry graph."

PROVIDER_TIERS = {"groq": Tier.SMALL_CLOUD, "openrouter": Tier.STRONG_CLOUD, "ollama": Tier.LOCAL}


@dataclass(frozen=True)
class Piece:
    chunk_id: int
    text: str
    complexity: str
    tier: Tier


class State(TypedDict):
    batches: list[list[Piece]]
    problem: str | None  # why the run had to stop
    outcome: str


def plan_tier(text: str, settings: Settings) -> tuple[str, Tier]:
    """The rating of a chunk (logged), and the tier that will read it."""
    rating = rate(text)
    # An exception to BR-7 for extraction only: unsure means Medium, not High (decisions A20).
    level = Complexity.MEDIUM if rating.uncertain else rating.level
    provider = settings.extraction_provider
    tier = TIER_FOR_COMPLEXITY[level] if provider == "router" else PROVIDER_TIERS[provider]
    return level.value, tier


def make_batches(pieces: list[Piece], size: int) -> list[list[Piece]]:
    batches: list[list[Piece]] = []
    for piece in pieces:
        if batches and len(batches[-1]) < size and batches[-1][-1].tier is piece.tier:
            batches[-1].append(piece)
        else:
            batches.append([piece])
    return batches


def _set(session_factory: SessionFactory, document_id: int, status: str, error: str | None = None) -> None:
    with session_factory() as db:
        db.execute(
            update(Document).where(Document.document_id == document_id).values(graph_status=status, graph_error=error)
        )
        db.commit()


def _retry_after(error: ModelCallError) -> float | None:
    """The waiting time the provider asked for, if it sent one."""
    response = getattr(error.__cause__, "response", None)
    try:
        return float(response.headers["retry-after"])
    except (AttributeError, KeyError, TypeError, ValueError):
        return None


class _Run:
    def __init__(self, document_id, session_factory, settings, sleep):
        self.document_id = document_id
        self.session_factory = session_factory
        self.settings = settings
        self.sleep = sleep
        self.user_id = 0
        self.failed: list[str] = []  # one category per chunk that could not be read
        self.total = 0

    # ---- the nodes of the graph ----

    def plan(self, state: State) -> dict:
        with self.session_factory() as db:
            chunks = db.scalars(
                select(DocumentChunk)
                .where(DocumentChunk.document_id == self.document_id, DocumentChunk.extracted_at.is_(None))
                .order_by(DocumentChunk.position)
            ).all()
            pieces = [Piece(c.chunk_id, c.text, *plan_tier(c.text, self.settings)) for c in chunks]
        self.total = len(pieces)
        _set(self.session_factory, self.document_id, EXTRACTING)
        return {"batches": make_batches(pieces, max(1, self.settings.extraction_batch_size))}

    def extract(self, state: State) -> dict:
        batch, rest = state["batches"][0], state["batches"][1:]
        try:
            answer, retried = self.call(batch)
        except ModelCallError as error:
            if error.kind == "rate_limited":
                return {"batches": [], "outcome": PAUSED, "problem": PAUSE_REASON}
            logger.warning("Graph of document %s stopped: %s", self.document_id, error.message)
            return {"batches": [], "outcome": STOPPED, "problem": stop_reason(error)}
        except BadAnswer as error:
            if len(batch) > 1:  # find the chunk that causes it
                return {"batches": [[piece] for piece in batch] + rest}
            logger.warning("Chunk %s could not be read: %s", batch[0].chunk_id, error)
            self.log(batch, error.model, error.seconds, error.cost, "Failed", str(error))
            self.failed.append(error.category)
            return {"batches": rest}

        try:
            self.save(batch, answer.extraction)
        except EmbeddingError as error:
            return {"batches": [], "outcome": STOPPED, "problem": str(error)}
        status = "Retried" if retried or answer.note else "Success"
        self.log(batch, answer.model, answer.seconds, answer.cost, status, answer.note)
        return {"batches": rest}

    def finish(self, state: State) -> dict:
        outcome = state["outcome"]
        if outcome == PAUSED:
            _set(self.session_factory, self.document_id, PENDING, state["problem"])
        elif outcome == STOPPED:
            _set(self.session_factory, self.document_id, FAILED, state["problem"])
        elif self.failed:
            reason = (
                f"{len(self.failed)} of {self.total} pieces could not be read: "
                f"{PIECE_REASONS[self.failed[-1]]}. Press Retry graph."
            )
            _set(self.session_factory, self.document_id, FAILED, reason)
        else:
            _set(self.session_factory, self.document_id, READY)
        return {}

    # ---- helpers ----

    def call(self, batch: list[Piece]):
        """Ask the model, waiting on rate limits and trying a bad answer once more.
        With EXTRACTION_PROVIDER=router an unavailable tier falls back upward, like chat."""
        texts = [piece.text for piece in batch]
        routed = self.settings.extraction_provider == "router"
        tier = batch[0].tier
        tried = [tier]
        waits = bad = 0
        while True:
            try:
                return extraction_llm.ask(texts, tier, self.settings), waits + bad > 0
            except ModelCallError as error:
                following = next_tier(tier, error.kind, tried) if routed else None
                if following is not None:
                    tier = following
                    tried.append(tier)
                    continue
                if error.kind not in {"rate_limited", "unreachable", "server_error"}:
                    raise
                if waits >= self.settings.extraction_max_retries:
                    raise
                wait = _retry_after(error) or self.settings.extraction_retry_seconds * 2**waits
                if wait > LONGEST_WAIT_SECONDS:
                    raise
                self.sleep(wait)
                waits += 1
            except BadAnswer:
                bad += 1
                if bad >= MAX_BATCH_ATTEMPTS:
                    raise

    def save(self, batch: list[Piece], extraction: Extraction) -> None:
        for number, piece in enumerate(batch, start=1):
            # With one piece, every item belongs to it, whatever number the model wrote.
            mine = lambda item: len(batch) == 1 or item.chunk == number  # noqa: E731
            entities: list[Entity] = [e for e in extraction.entities if mine(e) and e.name.strip()]
            relations: list[Relation] = [r for r in extraction.relations if mine(r)]
            vectors = (
                embed_chunks([graph_store.entity_text(e) for e in entities], self.settings) if entities else []
            )
            with self.session_factory() as db:
                lock_knowledge_base(db, self.user_id)
                chunk = db.get(DocumentChunk, piece.chunk_id, populate_existing=True)
                if chunk is None:
                    return  # the document was deleted or re-indexed while we were working
                skipped = graph_store.save_chunk(
                    db, self.user_id, self.document_id, piece.chunk_id, entities, vectors, relations, self.settings
                )
                if skipped:
                    logger.info("Chunk %s: %s relation(s) without two known ends", piece.chunk_id, skipped)
                chunk.extracted_at = datetime.now(timezone.utc)
                db.commit()

    def log(self, batch, model, seconds, cost, status, note=None) -> None:
        """One row per chunk. A batch call's time and cost are shared equally."""
        with self.session_factory() as db:
            if db.get(Document, self.document_id) is None:
                return
            existing = set(
                db.scalars(
                    select(DocumentChunk.chunk_id).where(
                        DocumentChunk.chunk_id.in_([p.chunk_id for p in batch])
                    )
                )
            )
            for piece in batch:
                db.add(
                    GraphExtractionLog(
                        user_id=self.user_id,
                        document_id=self.document_id,
                        chunk_id=piece.chunk_id if piece.chunk_id in existing else None,
                        complexity=piece.complexity,
                        model_used=model[:100],
                        response_time=round(seconds / len(batch), 3),
                        cost=None if cost is None else cost / len(batch),
                        status=status,
                        note=note,
                    )
                )
            db.commit()


def build_graph(
    document_id: int,
    session_factory: SessionFactory,
    settings: Settings,
    sleep: Callable[[float], None] = time.sleep,
) -> str:
    """Extract everything not yet extracted. Returns "done", "paused" or "stopped"."""
    run = _Run(document_id, session_factory, settings, sleep)
    with session_factory() as db:
        document = db.get(Document, document_id)
        if document is None or document.status != INDEXED:
            return STOPPED
        run.user_id = document.user_id

    graph = StateGraph(State)
    graph.add_node("plan", run.plan)
    graph.add_node("extract", run.extract)
    graph.add_node("finish", run.finish)
    graph.add_edge(START, "plan")
    next_step = lambda state: "extract" if state["batches"] else "finish"  # noqa: E731
    graph.add_conditional_edges("plan", next_step, ["extract", "finish"])
    graph.add_conditional_edges("extract", next_step, ["extract", "finish"])
    graph.add_edge("finish", END)

    try:
        result = graph.compile().invoke(
            {"batches": [], "problem": None, "outcome": DONE}, {"recursion_limit": 100_000}
        )
    except Exception:
        logger.exception("Could not build the graph of document %s", document_id)
        _set(session_factory, document_id, FAILED, "Something went wrong while building the graph. Press Retry graph.")
        return STOPPED
    return result["outcome"]
