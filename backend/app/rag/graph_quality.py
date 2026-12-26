"""The passes that run after a document's pieces are saved (decisions A42).

    merge   join entities that are the same thing (rules, then similarity, then a model's yes/no)
    link    one model call proposing relations between entities from DIFFERENT pieces
    score   importance = number of chunks that mention the entity + number of its relations

Merge and link are extras: if the model cannot answer, the graph is still Ready without them.
"""

import logging

from sqlalchemy import delete, func, or_, select, text
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.locks import lock_knowledge_base
from app.models.graph import GraphEntity, GraphEntityChunk, GraphExtractionLog, GraphRelation, GraphRelationChunk
from app.rag import extraction_llm, graph_rules
from app.routing.types import ModelCallError, Tier
from app.services.chat_stream_types import SessionFactory

logger = logging.getLogger(__name__)

PAIRS_PER_CALL = 10
NEIGHBOURS = 5  # how many close entities are looked at for each entity of the document


# ---------- importance ----------

_SCORE = text("""
UPDATE graph_entities e SET importance =
    (SELECT count(*) FROM graph_entity_chunks c WHERE c.entity_id = e.entity_id)
  + (SELECT count(*) FROM graph_relations r WHERE r.source_entity_id = e.entity_id)
  + (SELECT count(*) FROM graph_relations r WHERE r.target_entity_id = e.entity_id)
WHERE e.user_id = :user_id
""")


def update_importance(db: Session, user_id: int) -> None:
    """Mentions plus connections, for every entity of the user (no commit)."""
    db.execute(_SCORE, {"user_id": user_id})


def known_names(
    db: Session, user_id: int, collection_id: int | None, limit: int, project_id: int | None = None
) -> list[str]:
    """The most important names already used in the same collection (or in Unsorted, or the project)."""
    from app.models.document import Document

    same = Document.collection_id.is_(None) if collection_id is None else Document.collection_id == collection_id
    supported = (
        select(GraphEntityChunk.entity_id)
        .join(Document, Document.document_id == GraphEntityChunk.document_id)
        .where(Document.user_id == user_id, same, Document.project_id.is_not_distinct_from(project_id))
    )
    return list(
        db.scalars(
            select(GraphEntity.name)
            .where(GraphEntity.user_id == user_id, GraphEntity.entity_id.in_(supported))
            .order_by(GraphEntity.importance.desc(), GraphEntity.entity_id)
            .limit(limit)
        )
    )


# ---------- merging ----------


def merge_entities(db: Session, keep_id: int, drop_id: int) -> None:
    """Move everything of one entity to another and delete it (no commit)."""
    keep, drop = db.get(GraphEntity, keep_id), db.get(GraphEntity, drop_id)
    if keep is None or drop is None or keep is drop:
        return
    for link in db.scalars(select(GraphEntityChunk).where(GraphEntityChunk.entity_id == drop_id)).all():
        if db.get(GraphEntityChunk, {"entity_id": keep_id, "chunk_id": link.chunk_id}) is None:
            db.add(
                GraphEntityChunk(
                    entity_id=keep_id,
                    chunk_id=link.chunk_id,
                    document_id=link.document_id,
                    description=link.description,
                )
            )
    db.execute(delete(GraphEntityChunk).where(GraphEntityChunk.entity_id == drop_id))
    db.flush()

    relations = db.scalars(
        select(GraphRelation).where(
            or_(GraphRelation.source_entity_id == drop_id, GraphRelation.target_entity_id == drop_id)
        )
    ).all()
    for relation in relations:
        source = keep_id if relation.source_entity_id == drop_id else relation.source_entity_id
        target = keep_id if relation.target_entity_id == drop_id else relation.target_entity_id
        twin = db.scalar(
            select(GraphRelation).where(
                GraphRelation.source_entity_id == source,
                GraphRelation.target_entity_id == target,
                GraphRelation.relation_type == relation.relation_type,
            )
        )
        if source != target and twin is None:
            relation.source_entity_id, relation.target_entity_id = source, target
        else:
            if twin is not None:  # the same relation exists already: keep its support
                for link in db.scalars(
                    select(GraphRelationChunk).where(GraphRelationChunk.relation_id == relation.relation_id)
                ).all():
                    key = {"relation_id": twin.relation_id, "chunk_id": link.chunk_id}
                    if db.get(GraphRelationChunk, key) is None:
                        db.add(GraphRelationChunk(document_id=link.document_id, **key))
            db.delete(relation)
        db.flush()
    if not keep.description:
        keep.description = drop.description
    db.delete(drop)
    db.flush()


def find_pairs(db: Session, user_id: int, document_id: int, settings: Settings):
    """Pairs (id, id, similarity) worth merging: an entity of this document and a close one of the
    same type, not forbidden by the name rules."""
    mine = db.scalars(
        select(GraphEntity)
        .where(
            GraphEntity.user_id == user_id,
            GraphEntity.embedding.is_not(None),
            GraphEntity.entity_id.in_(
                select(GraphEntityChunk.entity_id).where(GraphEntityChunk.document_id == document_id)
            ),
        )
        .order_by(GraphEntity.entity_id)
    ).all()
    floor = settings.entity_merge_ask_similarity
    pairs: dict[tuple[int, int], float] = {}
    for entity in mine:
        distance = GraphEntity.embedding.cosine_distance(entity.embedding)
        rows = db.execute(
            select(GraphEntity, distance)
            .where(
                GraphEntity.user_id == user_id,
                GraphEntity.project_id.is_not_distinct_from(entity.project_id),
                GraphEntity.entity_type == entity.entity_type,
                GraphEntity.entity_id != entity.entity_id,
                GraphEntity.embedding.is_not(None),
            )
            .order_by(distance)
            .limit(NEIGHBOURS)
        ).all()
        for other, far in rows:
            similarity = 1 - float(far)
            if similarity < floor or graph_rules.never_merge(entity.name, other.name):
                continue
            pairs[tuple(sorted((entity.entity_id, other.entity_id)))] = similarity
    return [(a, b, s) for (a, b), s in sorted(pairs.items(), key=lambda item: -item[1])]


class Quality:
    """Runs the passes for one document."""

    def __init__(self, user_id: int, document_id: int, session_factory: SessionFactory, settings: Settings, tier: Tier):
        self.user_id = user_id
        self.document_id = document_id
        self.session_factory = session_factory
        self.settings = settings
        self.tier = tier

    def _log(self, answer, note: str) -> None:
        with self.session_factory() as db:
            db.add(
                GraphExtractionLog(
                    user_id=self.user_id,
                    document_id=self.document_id,
                    chunk_id=None,
                    complexity="Medium",
                    model_used=answer.model[:100],
                    response_time=answer.seconds,
                    cost=answer.cost,
                    status="Success",
                    note=note,
                )
            )
            db.commit()

    def _merge(self, pairs: list[tuple[int, int]], gone: dict[int, int]) -> None:
        """Merge each pair, following earlier merges. The more important entity stays."""
        for first, second in pairs:
            while first in gone:
                first = gone[first]
            while second in gone:
                second = gone[second]
            if first == second:
                continue
            with self.session_factory() as db:
                lock_knowledge_base(db, self.user_id)
                a, b = db.get(GraphEntity, first), db.get(GraphEntity, second)
                if a is None or b is None or graph_rules.never_merge(a.name, b.name):
                    continue  # checked again: a chain of merges must not break a rule
                keep, drop = (a, b) if (a.importance, -a.entity_id) >= (b.importance, -b.entity_id) else (b, a)
                keep_id, drop_id = keep.entity_id, drop.entity_id
                merge_entities(db, keep_id, drop_id)
                db.commit()
            gone[drop_id] = keep_id

    def merge(self) -> None:
        with self.session_factory() as db:
            update_importance(db, self.user_id)
            db.commit()
            found = find_pairs(db, self.user_id, self.document_id, self.settings)
        sure = [(a, b) for a, b, similarity in found if similarity >= self.settings.entity_merge_similarity]
        gone: dict[int, int] = {}
        self._merge(sure, gone)

        unsure = [
            (a, b)
            for a, b, similarity in found
            if similarity < self.settings.entity_merge_similarity and a not in gone and b not in gone
        ][: self.settings.merge_max_questions]
        for start in range(0, len(unsure), PAIRS_PER_CALL):
            batch = unsure[start : start + PAIRS_PER_CALL]
            with self.session_factory() as db:
                named = []
                for a, b in batch:
                    x, y = db.get(GraphEntity, a), db.get(GraphEntity, b)
                    if x is not None and y is not None:
                        named.append(((a, b), (x.name, x.description, y.name, y.description)))
            if not named:
                continue
            try:
                answer = extraction_llm.ask_same([texts for _, texts in named], self.tier, self.settings)
            except (ModelCallError, extraction_llm.BadAnswer) as error:
                logger.warning("Merge check skipped for document %s: %s", self.document_id, error)
                return  # unsure means: keep them apart
            self._log(answer, f"merge check of {len(named)} pair(s)")
            same = set(answer.value.same)
            self._merge([pair for number, (pair, _) in enumerate(named, start=1) if number in same], gone)

    def link(self) -> None:
        """Ask once for relations between entities that never appear in the same piece."""
        with self.session_factory() as db:
            rows = db.execute(
                select(GraphEntity.entity_id, GraphEntity.name, GraphEntity.description, GraphEntityChunk.chunk_id)
                .join(GraphEntityChunk, GraphEntityChunk.entity_id == GraphEntity.entity_id)
                .where(GraphEntityChunk.document_id == self.document_id)
            ).all()
        pieces: dict[int, set[int]] = {}
        about: dict[int, tuple[str, str]] = {}
        for entity_id, name, description, chunk_id in rows:
            pieces.setdefault(entity_id, set()).add(chunk_id)
            about[entity_id] = (name, description)
        if len({chunk for chunks in pieces.values() for chunk in chunks}) < 2:
            return  # one piece: there is nothing to connect across
        chosen = sorted(pieces, key=lambda i: (-len(pieces[i]), i))[: self.settings.link_max_entities]
        try:
            answer = extraction_llm.ask_links([about[i] for i in chosen], self.tier, self.settings)
        except (ModelCallError, extraction_llm.BadAnswer) as error:
            logger.warning("Linking skipped for document %s: %s", self.document_id, error)
            return
        self._log(answer, f"linking pass over {len(chosen)} entities")

        by_name = {about[i][0].casefold(): i for i in chosen}
        with self.session_factory() as db:
            lock_knowledge_base(db, self.user_id)
            added = 0
            for proposal in answer.value.relations:
                source = by_name.get(proposal.source.strip().casefold())
                target = by_name.get(proposal.target.strip().casefold())
                label = " ".join(proposal.label.split())[:100].lower()
                if source is None or target is None or source == target or not label:
                    continue
                if pieces[source] & pieces[target]:
                    continue  # they share a piece, which was already read as a whole
                if db.get(GraphEntity, source) is None or db.get(GraphEntity, target) is None:
                    continue
                related = db.scalar(
                    select(func.count()).select_from(GraphRelation).where(
                        or_(
                            (GraphRelation.source_entity_id == source) & (GraphRelation.target_entity_id == target),
                            (GraphRelation.source_entity_id == target) & (GraphRelation.target_entity_id == source),
                        )
                    )
                )
                if related:
                    continue
                relation = GraphRelation(
                    user_id=self.user_id,
                    project_id=db.get(GraphEntity, source).project_id,
                    source_entity_id=source,
                    target_entity_id=target,
                    relation_type=label,
                    linked=True,
                )
                db.add(relation)
                db.flush()
                # supported by one piece of each end, so deleting the document removes it
                for chunk_id in {min(pieces[source]), min(pieces[target])}:
                    db.add(
                        GraphRelationChunk(
                            relation_id=relation.relation_id, chunk_id=chunk_id, document_id=self.document_id
                        )
                    )
                added += 1
                if added >= self.settings.link_max_relations:
                    break
            db.commit()

    def run(self) -> None:
        self.merge()
        self.link()
        with self.session_factory() as db:
            update_importance(db, self.user_id)
            db.commit()
