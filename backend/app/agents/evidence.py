"""What the researcher may read: only retrieval that already exists, plus this chat.

  documents  the GraphRAG retrieval of chat, with the chat's scope (nothing when the scope is off)
  memory     the user's memories that fit the subtask (memory_service.recall_for_chat)
  project    the accepted project state, in a chat of a project
  chat       the last messages of this chat
"""

import logging
from dataclasses import dataclass, replace

from app.agents.engine import Run
from app.agents.prompts import data_block
from app.memory import service as memory_service
from app.models.project import Project
from app.rag import retrieval
from app.services.graph_service import Scope
from app.tracking import state as tracking_state

logger = logging.getLogger(__name__)

CHAT_MESSAGES = 6
CHAT_CHARS = 1500  # the newest part of the conversation


class Found:
    """Everything used by the whole task, for the citations and the chips under the answer."""

    def __init__(self) -> None:
        self.sources: dict[int, retrieval.Source] = {}  # chunk id -> source, numbered once per task
        self.entity_ids: dict[int, None] = {}
        self.relation_ids: dict[int, None] = {}
        self.seed_ids: dict[int, None] = {}
        self.memories: dict[int, str] = {}
        self.project = False

    def used(self) -> dict:
        """The same shape chat saves in message_retrievals."""
        return {"sources": list(self.sources.values()), "entity_ids": list(self.entity_ids),
                "relation_ids": list(self.relation_ids), "seed_ids": list(self.seed_ids)}


@dataclass(frozen=True)
class Evidence:
    text: str  # the data blocks
    tags: set[str]  # the source tags a finding may use


def chat_context(run: Run) -> str:
    """The conversation before the request (and the request itself)."""
    lines = [f"{m['role']}: {m['content']}" for m in run.turn.prompt[1:]][-CHAT_MESSAGES:]
    return "\n".join(lines)[-CHAT_CHARS:]


def _documents(run: Run, found: Found, query: str) -> list[retrieval.Source]:
    turn = run.turn
    values: dict = {}
    scope = Scope(collection_id=turn.collection_id, document_ids=turn.document_ids)
    for _, step_values in retrieval.retrieve(turn.user_id, query, run.session_factory, run.settings, scope):
        values.update(step_values)
    for entity in values.get("entities", []):
        found.entity_ids[entity["entity_id"]] = None
    for relation in values.get("relations", []):
        found.relation_ids[relation["relation_id"]] = None
    for seed in values.get("seeds", []):
        found.seed_ids[seed["entity_id"]] = None
    numbered = []
    for source in values.get("sources", []):
        known = found.sources.get(source.chunk_id)
        if known is None:
            known = found.sources[source.chunk_id] = replace(source, number=len(found.sources) + 1)
        numbered.append(known)
    return numbered


def gather(run: Run, found: Found, query: str) -> Evidence:
    turn = run.turn
    blocks, tags = [], set()
    if turn.use_knowledge:
        for source in _documents(run, found, query):
            page = f", page {source.page_no}" if source.page_no else ""
            blocks.append(data_block(str(source.number), f"({source.file_name}{page})\n{source.text}"))
            tags.add(str(source.number))
    memories, _ = memory_service.recall_for_chat(run.session_factory, run.settings, turn.user_id, query)
    if memories:
        found.memories.update({m["memory_id"]: m["text"] for m in memories})
        blocks.append(data_block("memory", "\n".join(f"- {m['text']}" for m in memories)))
        tags.add("memory")
    if turn.project_id is not None:
        try:
            with run.session_factory() as db:
                project = db.get(Project, turn.project_id)
                if project is not None:
                    state = tracking_state.prompt_block(db, project, run.settings)
                    notes = f"Project: {project.title}. {(project.description or '')[:500]}\n{state}"
                    blocks.append(data_block("project", notes))
                    tags.add("project")
                    found.project = found.project or bool(state)
        except Exception:
            logger.warning("Task %s: could not read the project of the chat", run.run_id, exc_info=True)
    context = chat_context(run)
    if context:
        blocks.append(data_block("chat", context))
        tags.add("chat")
    return Evidence("\n\n".join(blocks) or "(no material was found)", tags)
