"""What the researcher may read: retrieval that already exists, this chat, and web results.

  documents  the GraphRAG retrieval of chat, with the chat's scope (nothing when the scope is off)
  memory     the user's memories that fit the subtask (memory_service.recall_for_chat)
  project    the project block of a project chat (services/project_context.py)
  chat       the last messages of this chat
  web        the results of this subtask's search (pipeline.py runs the searches)

Documents and web results share one row of numbers, so "[3]" always means one thing.
"""

from dataclasses import dataclass, replace

from app.agents.engine import Run
from app.agents.prompts import data_block
from app.memory import service as memory_service
from app.rag import retrieval
from app.services.graph_service import Scope

CHAT_MESSAGES = 6
CHAT_CHARS = 1500  # the newest part of the conversation
WEB_RESULTS_PER_SUBTASK = 3
WEB_SNIPPET_CHARS = 300  # short: several researchers share a free plan's tokens per minute


class Found:
    """Everything used by the whole task, for the citations, the Sources list and the chips."""

    def __init__(self) -> None:
        self.sources: dict[int, retrieval.Source] = {}  # chunk id -> source, numbered once per task
        self.web: dict[str, dict] = {}  # url -> {number, title, url, domain, snippet}
        self.queries: list[str] = []
        self.search_ids: list[int] = []
        self.web_note: str | None = None
        self.entity_ids: dict[int, None] = {}
        self.relation_ids: dict[int, None] = {}
        self.seed_ids: dict[int, None] = {}
        self.memories: dict[int, str] = {}
        self.project = False

    def next_number(self) -> int:
        return len(self.sources) + len(self.web) + 1

    def add_web(self, result: dict) -> dict:
        known = self.web.get(result["url"])
        if known is None:
            known = self.web[result["url"]] = {"number": self.next_number(), **result}
        return known

    def used(self) -> dict:
        """The same shape chat saves in message_retrievals."""
        return {"sources": list(self.sources.values()), "entity_ids": list(self.entity_ids),
                "relation_ids": list(self.relation_ids), "seed_ids": list(self.seed_ids)}

    def web_shown(self) -> dict:
        """What is saved with the answer about the web."""
        keep = ("number", "title", "url", "domain")
        return {"queries": self.queries, "results": [{k: r[k] for k in keep} for r in self.web.values()],
                "searches": len(self.search_ids), "note": self.web_note}


@dataclass(frozen=True)
class Evidence:
    text: str  # the data blocks
    tags: set[str]  # the source tags a finding may use
    documents: str = ""  # only the document blocks (the reviewer checks claims against them)


def chat_context(run: Run) -> str:
    """The conversation before the request (and the request itself)."""
    lines = [f"{m['role']}: {m['content']}" for m in run.turn.prompt[1:]][-CHAT_MESSAGES:]
    return "\n".join(lines)[-CHAT_CHARS:]


def user_messages(run: Run) -> str:
    """Only what the USER said. The planner writes web queries, so it must not see replies (they can
    repeat memories or documents)."""
    lines = [m["content"] for m in run.turn.prompt[1:] if m["role"] == "user"][:-1][-2:]
    return "\n".join(lines)[-CHAT_CHARS:]


def _documents(run: Run, found: Found, query: str) -> list[retrieval.Source]:
    turn = run.turn
    values: dict = {}
    scope = Scope(
        collection_id=turn.collection_id, document_ids=turn.document_ids, project_id=turn.documents_of_project
    )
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
            known = found.sources[source.chunk_id] = replace(source, number=found.next_number())
        numbered.append(known)
    return numbered


def gather(run: Run, found: Found, query: str) -> Evidence:
    """Everything except the web (web.py results are added by the pipeline)."""
    turn = run.turn
    blocks, documents, tags = [], [], {"general"}
    if turn.use_knowledge:
        for source in _documents(run, found, query):
            page = f", page {source.page_no}" if source.page_no else ""
            documents.append(data_block(str(source.number), f"({source.file_name}{page})\n{source.text}"))
            tags.add(str(source.number))
        blocks += documents
    memories, _ = memory_service.recall_for_chat(run.session_factory, run.settings, turn.user_id, query)
    if memories:
        found.memories.update({m["memory_id"]: m["text"] for m in memories})
        blocks.append(data_block("memory", "\n".join(f"- {m['text']}" for m in memories)))
        tags.add("memory")
    if turn.project_data:
        blocks.append(data_block("project", turn.project_data))
        tags.add("project")
        found.project = found.project or turn.uses_project_notes
    context = chat_context(run)
    if context:
        blocks.append(data_block("chat", context))
        tags.add("chat")
    return Evidence("\n\n".join(blocks), tags, "\n\n".join(documents))


def with_web(evidence: Evidence, found: Found, results: list[dict]) -> Evidence:
    blocks, tags = [evidence.text], set(evidence.tags)
    for result in results[:WEB_RESULTS_PER_SUBTASK]:
        known = found.add_web(result)
        head = f"(web: {known['title']}, {known['domain']})"
        blocks.append(data_block(str(known["number"]), head + "\n" + known["snippet"][:WEB_SNIPPET_CHARS]))
        tags.add(str(known["number"]))
    return Evidence("\n\n".join(b for b in blocks if b), tags, evidence.documents)
