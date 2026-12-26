"""The user's knowledge graph for the screens (FR-28, decisions A43). Only the user's own data (BR-27).

Graph screens never draw everything: an overview of the most important entities first, then
filters, then one entity's neighbourhood, then details. So the server first ranks light rows
(id, type, importance), picks at most `max_nodes`, and only then loads names and descriptions.

A "scope" is the set of documents looked at: all, one collection, "Unsorted", or chosen ones.
An entity is in scope when a chunk of such a document mentions it.
"""

from collections import defaultdict
from dataclasses import dataclass

from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session, aliased

from app.core.config import Settings
from app.db.locks import lock_knowledge_base
from app.models.chat import Chat, Message
from app.models.collection import Collection
from app.models.document import Document, DocumentChunk
from app.models.graph import GraphEntity, GraphEntityChunk, GraphRelation, GraphRelationChunk
from app.models.retrieval import MessageRetrieval
from app.rag.graph_quality import update_importance
from app.rag.graph_rules import never_merge

SOURCE_LIMIT = 20  # source chunks shown for one entity
SNIPPET_CHARS = 300
# Looking for suspected duplicates compares every pair, so it is skipped for a very large graph.
DUPLICATE_CHECK_LIMIT = 3000
TRIGRAM_FLOOR = 0.3  # how alike a name must be to count as a fuzzy match


class GraphError(Exception):
    """Something asked for is not there (or belongs to somebody else)."""


@dataclass(frozen=True)
class Scope:
    """Which documents to look at. Nothing set = all of the user's documents."""

    collection_id: int | None = None
    unsorted: bool = False
    document_ids: tuple[int, ...] = ()
    project_id: int | None = None  # a project's own documents (only retrieval uses this)


def scoped_documents(db: Session, user_id: int, scope: Scope):
    """A query for the document ids of the scope. Asking for somebody else's id is "not found"."""
    where = [Document.user_id == user_id, Document.project_id.is_(None)]
    if scope.collection_id is not None:
        owned = db.scalar(
            select(Collection.collection_id).where(
                Collection.collection_id == scope.collection_id, Collection.user_id == user_id
            )
        )
        if owned is None:
            raise GraphError("Collection not found")
        where.append(Document.collection_id == scope.collection_id)
    elif scope.unsorted:
        where.append(Document.collection_id.is_(None))
    if scope.document_ids:
        found = db.scalar(
            select(func.count()).select_from(Document).where(
                Document.user_id == user_id, Document.document_id.in_(scope.document_ids)
            )
        )
        if found != len(set(scope.document_ids)):
            raise GraphError("Document not found")
        where.append(Document.document_id.in_(scope.document_ids))
    return select(Document.document_id).where(*where)


def _in_scope(documents):
    return GraphEntity.entity_id.in_(
        select(GraphEntityChunk.entity_id).where(GraphEntityChunk.document_id.in_(documents))
    )


def _relations_in_scope(db: Session, user_id: int, documents) -> list[tuple[int, int, int]]:
    """(relation id, source, target) of the relations a chunk in scope supports."""
    return [
        tuple(row)
        for row in db.execute(
            select(GraphRelation.relation_id, GraphRelation.source_entity_id, GraphRelation.target_entity_id)
            .where(
                GraphRelation.user_id == user_id,
                GraphRelation.relation_id.in_(
                    select(GraphRelationChunk.relation_id).where(GraphRelationChunk.document_id.in_(documents))
                ),
            )
            .order_by(GraphRelation.relation_id)
        )
    ]


def _like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


# ---------- details of the chosen nodes ----------


def _nodes(db: Session, ids: list[int], documents) -> list[dict]:
    """Full node data, in the order of `ids`, naming only documents that are in scope."""
    entities = {e.entity_id: e for e in db.scalars(select(GraphEntity).where(GraphEntity.entity_id.in_(ids)))}
    names: dict[int, list[str]] = defaultdict(list)
    for entity_id, file_name in db.execute(
        select(GraphEntityChunk.entity_id, Document.file_name)
        .join(Document, Document.document_id == GraphEntityChunk.document_id)
        .where(GraphEntityChunk.entity_id.in_(ids), GraphEntityChunk.document_id.in_(documents))
        .distinct()
        .order_by(Document.file_name)
    ):
        names[entity_id].append(file_name)
    return [
        {
            "entity_id": i,
            "name": entities[i].name,
            "entity_type": entities[i].entity_type,
            "description": entities[i].description,
            "importance": entities[i].importance,
            "documents": names.get(i, []),
        }
        for i in ids
        if i in entities
    ]


def _relations(db: Session, relation_ids: list[int]) -> list[GraphRelation]:
    return list(
        db.scalars(
            select(GraphRelation)
            .where(GraphRelation.relation_id.in_(relation_ids))
            .order_by(GraphRelation.relation_id)
        )
    )


# ---------- the graph view ----------


def graph_view(
    db: Session,
    user_id: int,
    settings: Settings,
    *,
    scope: Scope = Scope(),
    types: tuple[str, ...] = (),
    search: str = "",
    focus: int | None = None,
    depth: int = 1,
    max_nodes: int | None = None,
    min_connections: int = 0,
    include_documents: bool = False,
    include_unconnected: bool = False,
) -> dict:
    """The overview, or (with `search` or `focus`) the neighbourhood of what was found.

    Connections are counted inside the scope. `max_nodes` is cut to the server's cap; when more
    would qualify, the most important are shown (nearest first in a neighbourhood)."""
    limit = min(max_nodes or settings.graph_view_default_nodes, settings.graph_view_max_nodes)
    documents = scoped_documents(db, user_id, scope)
    rows = db.execute(
        select(GraphEntity.entity_id, GraphEntity.entity_type, GraphEntity.importance).where(
            GraphEntity.user_id == user_id, GraphEntity.project_id.is_(None), _in_scope(documents)
        )
    ).all()
    importance = {i: score for i, _, score in rows}
    kind = {i: t for i, t, _ in rows}
    links = [link for link in _relations_in_scope(db, user_id, documents) if link[1] in kind and link[2] in kind]
    neighbours: dict[int, set[int]] = defaultdict(set)
    degree: dict[int, int] = defaultdict(int)
    for _, source, target in links:
        neighbours[source].add(target)
        neighbours[target].add(source)
        degree[source] += 1
        degree[target] += 1

    # which entities qualify at all
    wanted = {t.casefold() for t in types}
    allowed = {
        i
        for i in kind
        if (not wanted or kind[i].casefold() in wanted)
        and degree[i] >= max(min_connections, 0 if include_unconnected else 1)
    }

    # a search or a chosen entity narrows the view to its neighbourhood
    hops: dict[int, int] = {}
    starts: set[int] | None = None
    if focus is not None:
        if focus not in kind:
            raise GraphError("Entity not found")
        starts = {focus}
    elif search.strip():
        matched = db.scalars(
            select(GraphEntity.entity_id).where(
                GraphEntity.user_id == user_id,
                GraphEntity.name.ilike(f"%{_like(search.strip())}%", escape="\\"),
            )
        )
        starts = {i for i in matched if i in kind}
    if starts is not None:
        hops = {i: 0 for i in starts}
        frontier = set(starts)
        for step in range(1, max(1, min(depth, 3)) + 1):
            frontier = {n for i in frontier for n in neighbours[i] if n not in hops and n in allowed}
            hops.update({n: step for n in frontier})
        allowed = set(hops)  # what was asked for is shown even if a filter would hide it

    ranked = sorted(allowed, key=lambda i: (hops.get(i, 0), -importance[i], -degree[i], i))
    shown = ranked[:limit]
    visible = set(shown)
    edge_ids = [rid for rid, source, target in links if source in visible and target in visible]

    result = {
        "entities": _nodes(db, shown, documents),
        "relations": _relations(db, edge_ids),
        "total_entities": len(kind),
        "total_relations": len(links),
        "matching_entities": len(allowed),
        "truncated": len(allowed) > len(shown),
        "max_nodes": limit,
        "documents": [],
        "mentions": [],
    }
    if include_documents and shown:
        mentions = db.execute(
            select(GraphEntityChunk.document_id, GraphEntityChunk.entity_id, func.count())
            .where(GraphEntityChunk.entity_id.in_(shown), GraphEntityChunk.document_id.in_(documents))
            .group_by(GraphEntityChunk.document_id, GraphEntityChunk.entity_id)
        ).all()
        found = db.execute(
            select(Document.document_id, Document.file_name)
            .where(Document.document_id.in_({row[0] for row in mentions}))
            .order_by(Document.document_id)
        ).all()
        result["documents"] = [{"document_id": d, "name": n} for d, n in found]
        result["mentions"] = [{"document_id": d, "entity_id": e, "count": c} for d, e, c in mentions]
    return result


# ---------- one entity ----------


def entity_detail(db: Session, user_id: int, entity_id: int) -> dict | None:
    """Everything about one entity, or None when it does not exist or is somebody else's."""
    entity = db.scalar(select(GraphEntity).where(GraphEntity.entity_id == entity_id, GraphEntity.user_id == user_id))
    if entity is None:
        return None
    documents = select(Document.document_id).where(Document.user_id == user_id)
    [node] = _nodes(db, [entity_id], documents)

    node["mentions"] = [
        {"document_id": d, "file_name": n, "count": c}
        for d, n, c in db.execute(
            select(Document.document_id, Document.file_name, func.count())
            .join(GraphEntityChunk, GraphEntityChunk.document_id == Document.document_id)
            .where(GraphEntityChunk.entity_id == entity_id)
            .group_by(Document.document_id, Document.file_name)
            .order_by(func.count().desc(), Document.document_id)
        )
    ]
    other = aliased(GraphEntity)
    connections = []
    for column, opposite, direction in (
        (GraphRelation.source_entity_id, GraphRelation.target_entity_id, "out"),
        (GraphRelation.target_entity_id, GraphRelation.source_entity_id, "in"),
    ):
        for relation, neighbour in db.execute(
            select(GraphRelation, other).join(other, other.entity_id == opposite).where(column == entity_id)
        ):
            connections.append(
                {
                    "entity_id": neighbour.entity_id,
                    "name": neighbour.name,
                    "entity_type": neighbour.entity_type,
                    "relation_type": relation.relation_type,
                    "direction": direction,  # "out": this entity -> the other one
                    "linked": relation.linked,
                    "importance": neighbour.importance,
                }
            )
    node["connections"] = sorted(connections, key=lambda c: (-c["importance"], c["name"]))
    node["sources"] = [
        {
            "chunk_id": chunk.chunk_id,
            "document_id": chunk.document_id,
            "file_name": file_name,
            "page_no": chunk.page_no,
            "text": chunk.text[:SNIPPET_CHARS] + ("…" if len(chunk.text) > SNIPPET_CHARS else ""),
        }
        for chunk, file_name in db.execute(
            select(DocumentChunk, Document.file_name)
            .join(Document, Document.document_id == DocumentChunk.document_id)
            .join(GraphEntityChunk, GraphEntityChunk.chunk_id == DocumentChunk.chunk_id)
            .where(GraphEntityChunk.entity_id == entity_id, Document.user_id == user_id)
            .order_by(Document.document_id, DocumentChunk.position)
            .limit(SOURCE_LIMIT)
        )
    ]
    return node


# ---------- autocomplete ----------


def search_entities(db: Session, user_id: int, query: str, limit: int) -> list[dict]:
    """Names that start with the words typed, then names that contain them, then similar spellings."""
    wanted = query.strip()
    if not wanted:
        return []
    starts = GraphEntity.name.ilike(f"{_like(wanted)}%", escape="\\")
    contains = GraphEntity.name.ilike(f"%{_like(wanted)}%", escape="\\")
    alike = func.word_similarity(wanted, GraphEntity.name)
    rows = db.scalars(
        select(GraphEntity)
        .where(
            GraphEntity.user_id == user_id,
            GraphEntity.project_id.is_(None),
            or_(contains, alike >= TRIGRAM_FLOOR),
        )
        .order_by(starts.desc(), contains.desc(), alike.desc(), GraphEntity.importance.desc(), GraphEntity.entity_id)
        .limit(limit)
    )
    return [{"entity_id": e.entity_id, "name": e.name, "entity_type": e.entity_type} for e in rows]


# ---------- the small graph of one answer ----------


def focus_graph(
    db: Session, user_id: int, entity_ids: list[int], chunk_ids: list[int], settings: Settings
) -> dict:
    """Only what one answer used: the given entities (the closest matches) plus those the given
    chunks (the cited ones) mention, and entities that connect two of them. Ids that are not the
    user's are ignored."""
    mine = (GraphEntity.user_id == user_id,)
    used = set(db.scalars(select(GraphEntity.entity_id).where(*mine, GraphEntity.entity_id.in_(entity_ids))))
    used |= set(
        db.scalars(
            select(GraphEntity.entity_id)
            .join(GraphEntityChunk, GraphEntityChunk.entity_id == GraphEntity.entity_id)
            .where(*mine, GraphEntityChunk.chunk_id.in_(chunk_ids))
        )
    )
    limit = settings.graph_focus_max_nodes
    documents = select(Document.document_id).where(Document.user_id == user_id)

    def by_importance(ids) -> list[int]:
        return list(
            db.scalars(
                select(GraphEntity.entity_id)
                .where(GraphEntity.entity_id.in_(ids))
                .order_by(GraphEntity.importance.desc(), GraphEntity.entity_id)
            )
        )

    first = [i for i in dict.fromkeys(entity_ids) if i in used][:limit]  # the matches stay first
    shown = first + [i for i in by_importance(used - set(first))][: limit - len(first)]
    truncated = len(used) > len(shown)

    # a "bridge" is an unused entity related to two or more of the shown ones
    links = db.execute(
        select(GraphRelation.source_entity_id, GraphRelation.target_entity_id).where(
            GraphRelation.user_id == user_id,
            or_(GraphRelation.source_entity_id.in_(shown), GraphRelation.target_entity_id.in_(shown)),
        )
    ).all()
    touches: dict[int, set[int]] = defaultdict(set)
    for source, target in links:
        if source in used and target not in used:
            touches[target].add(source)
        if target in used and source not in used:
            touches[source].add(target)
    bridges = by_importance({i for i, ends in touches.items() if len(ends) > 1})[: limit - len(shown)]
    visible = shown + bridges

    relation_ids = list(
        db.scalars(
            select(GraphRelation.relation_id).where(
                GraphRelation.user_id == user_id,
                GraphRelation.source_entity_id.in_(visible),
                GraphRelation.target_entity_id.in_(visible),
            )
        )
    )
    return {
        "entities": _nodes(db, visible, documents),
        "relations": _relations(db, relation_ids),
        "used_entity_ids": shown,
        "truncated": truncated,
    }


def answer_graph(db: Session, user_id: int, message_id: int, settings: Settings) -> dict:
    """The focused graph of one saved reply (also works after a reload)."""
    stored = db.scalar(
        select(MessageRetrieval)
        .join(Message, Message.message_id == MessageRetrieval.message_id)
        .join(Chat, Chat.chat_id == Message.chat_id)
        .where(MessageRetrieval.message_id == message_id, Chat.user_id == user_id)
    )
    if stored is None:
        raise GraphError("No knowledge base answer with this id")
    cited = [s["chunk_id"] for s in stored.sources if s.get("cited")]
    return focus_graph(db, user_id, stored.seed_ids or [], cited, settings)


# ---------- health and clean-up ----------


def _unconnected(db: Session, user_id: int) -> set[int]:
    """Entities without a single relation."""
    ends = select(GraphRelation.source_entity_id).where(GraphRelation.user_id == user_id).union(
        select(GraphRelation.target_entity_id).where(GraphRelation.user_id == user_id)
    )
    return set(
        db.scalars(
            select(GraphEntity.entity_id).where(GraphEntity.user_id == user_id, GraphEntity.entity_id.not_in(ends))
        )
    )


def _suspected_pairs(db: Session, user_id: int, settings: Settings) -> list[tuple[int, int]] | None:
    """Pairs of the same type that look alike and that no name rule keeps apart."""
    total = db.scalar(select(func.count()).select_from(GraphEntity).where(GraphEntity.user_id == user_id))
    if total > DUPLICATE_CHECK_LIMIT:
        return None
    a, b = aliased(GraphEntity), aliased(GraphEntity)
    rows = db.execute(
        select(a.entity_id, a.name, b.entity_id, b.name).where(
            a.user_id == user_id,
            b.user_id == user_id,
            a.entity_id < b.entity_id,
            a.entity_type == b.entity_type,
            a.embedding.cosine_distance(b.embedding) <= 1 - settings.entity_merge_ask_similarity,
        )
    )
    return [(i, j) for i, first, j, second in rows if not never_merge(first, second)]


def graph_health(db: Session, user_id: int, settings: Settings, duplicates: bool = True) -> dict:
    """Health of the whole knowledge base, of each document and of each collection.
    `duplicates=False` skips the slow part (comparing every pair): the count is then None."""
    documents = db.scalars(
        select(Document).where(Document.user_id == user_id, Document.project_id.is_(None)).order_by(Document.document_id)
    ).all()
    entities: dict[int, set[int]] = defaultdict(set)  # document -> entities
    for document_id, entity_id in db.execute(
        select(GraphEntityChunk.document_id, GraphEntityChunk.entity_id)
        .join(GraphEntity, GraphEntity.entity_id == GraphEntityChunk.entity_id)
        .where(GraphEntity.user_id == user_id)
    ):
        entities[document_id].add(entity_id)
    relations: dict[int, set[int]] = defaultdict(set)
    for document_id, relation_id in db.execute(
        select(GraphRelationChunk.document_id, GraphRelationChunk.relation_id)
        .join(GraphRelation, GraphRelation.relation_id == GraphRelationChunk.relation_id)
        .where(GraphRelation.user_id == user_id)
    ):
        relations[document_id].add(relation_id)
    alone = _unconnected(db, user_id)
    pairs = _suspected_pairs(db, user_id, settings) if duplicates else None

    def health(chosen: list[Document]) -> dict:
        found = set().union(*(entities[d.document_id] for d in chosen))
        built = [d.graph_built_at for d in chosen if d.graph_built_at]
        return {
            "entities": len(found),
            "relations": len(set().union(*(relations[d.document_id] for d in chosen))),
            "unconnected": len(found & alone),
            "suspected_duplicates": None if pairs is None else sum(1 for i, j in pairs if i in found and j in found),
            "last_built": max(built) if built else None,
        }

    collections = db.scalars(
        select(Collection).where(Collection.user_id == user_id).order_by(func.lower(Collection.name))
    ).all()
    return {
        "overall": health(list(documents)),
        "documents": [{"document_id": d.document_id, **health([d])} for d in documents],
        "collections": [
            {
                "collection_id": c.collection_id,
                **health([d for d in documents if d.collection_id == c.collection_id]),
            }
            for c in collections
        ],
        "unsorted": health([d for d in documents if d.collection_id is None]),
    }


def delete_unconnected(db: Session, user_id: int, scope: Scope) -> int:
    """Delete entities without any relation. With a scope, only those mentioned NOWHERE outside it.
    A rebuild of a document can bring them back."""
    lock_knowledge_base(db, user_id)
    documents = scoped_documents(db, user_id, scope)
    alone = _unconnected(db, user_id)
    inside = set(db.scalars(select(GraphEntityChunk.entity_id).where(GraphEntityChunk.document_id.in_(documents))))
    outside = set(
        db.scalars(
            select(GraphEntityChunk.entity_id).where(
                GraphEntityChunk.entity_id.in_(alone), GraphEntityChunk.document_id.not_in(documents)
            )
        )
    )
    doomed = (alone & inside) - outside
    if doomed:
        db.execute(delete(GraphEntity).where(GraphEntity.entity_id.in_(doomed)))
        update_importance(db, user_id)
    db.commit()
    return len(doomed)
