"""Saving extracted entities and relations, merging duplicates, and removing what nothing supports.

Saving merges only equal names of the same type ("The Solar Lab" and "solar lab"). Similar
names are merged afterwards, with care, by graph_quality.py. Generic names are not stored.
"""

import re
import unicodedata

from sqlalchemy import delete, exists, select
from sqlalchemy.orm import Session

from app.models.graph import GraphEntity, GraphEntityChunk, GraphRelation, GraphRelationChunk
from app.rag.extraction_llm import ENTITY_TYPES, Entity, Relation
from app.rag.graph_rules import is_generic

_TYPES = {name.lower(): name for name in ENTITY_TYPES}


def normalize_name(name: str) -> str:
    """Lower case, one space between words, no leading article, no punctuation at the ends."""
    text = " ".join(unicodedata.normalize("NFKC", name).casefold().split())
    text = text.strip(" .,;:!?\"'`()[]{}*")
    return re.sub(r"^(the|a|an) ", "", text)[:200]


def clean_type(value: str) -> str:
    return _TYPES.get(value.strip().lower(), "Other")


def entity_text(entity: Entity) -> str:
    """What is embedded for an entity."""
    return f"{entity.name}. {entity.description}".strip()


def _by_name(
    db: Session, user_id: int, normalized: str, entity_type: str | None = None, project_id: int | None = None
) -> GraphEntity | None:
    """An entity of ONE knowledge base: the personal one (project_id None) or a project's."""
    statement = select(GraphEntity).where(
        GraphEntity.user_id == user_id,
        GraphEntity.project_id.is_not_distinct_from(project_id),
        GraphEntity.normalized_name == normalized,
    )
    if entity_type is not None:
        statement = statement.where(GraphEntity.entity_type == entity_type)
    return db.scalar(statement.order_by(GraphEntity.entity_id).limit(1))


def _link(db: Session, model, document_id: int, chunk_id: int, values: dict | None = None, **key) -> None:
    if db.get(model, {**key, "chunk_id": chunk_id}) is None:
        db.add(model(chunk_id=chunk_id, document_id=document_id, **key, **(values or {})))
        db.flush()


def save_chunk(
    db: Session,
    user_id: int,
    document_id: int,
    chunk_id: int,
    entities: list[Entity],
    vectors: list[list[float]],
    relations: list[Relation],
    project_id: int | None = None,
) -> int:
    """Store what one chunk contains (no commit). Returns how many relations had to be left out
    because one of their ends is not a known entity."""
    here: dict[str, GraphEntity] = {}  # the names this chunk used -> the stored entity
    for entity, vector in zip(entities, vectors, strict=True):
        normalized = normalize_name(entity.name)
        kind = clean_type(entity.type)
        if not normalized or is_generic(entity.name, kind):
            continue
        stored = _by_name(db, user_id, normalized, kind, project_id)
        if stored is None:
            stored = GraphEntity(
                user_id=user_id,
                project_id=project_id,
                name=entity.name.strip()[:200],
                normalized_name=normalized,
                entity_type=kind,
                description=entity.description.strip(),
                embedding=vector,
            )
            db.add(stored)
            db.flush()
        elif not stored.description:
            stored.description = entity.description.strip()
        here[normalized] = stored
        _link(
            db, GraphEntityChunk, document_id, chunk_id, {"description": entity.description.strip()},
            entity_id=stored.entity_id,
        )

    skipped = 0
    for relation in relations:
        ends = []
        for name in (relation.source, relation.target):
            normalized = normalize_name(name)
            ends.append(here.get(normalized) or _by_name(db, user_id, normalized, project_id=project_id))
        label = " ".join(relation.label.split())[:100].lower()
        source, target = ends
        if source is None or target is None or source is target or not label:
            skipped += 1
            continue
        stored = db.scalar(
            select(GraphRelation).where(
                GraphRelation.source_entity_id == source.entity_id,
                GraphRelation.target_entity_id == target.entity_id,
                GraphRelation.relation_type == label,
            )
        )
        if stored is None:
            stored = GraphRelation(
                user_id=user_id,
                project_id=project_id,
                source_entity_id=source.entity_id,
                target_entity_id=target.entity_id,
                relation_type=label,
            )
            db.add(stored)
            db.flush()
        _link(db, GraphRelationChunk, document_id, chunk_id, relation_id=stored.relation_id)
        for end in (source, target):  # a chunk that states a relation also mentions its ends
            _link(db, GraphEntityChunk, document_id, chunk_id, entity_id=end.entity_id)
    return skipped


def remove_unsupported(db: Session, user_id: int) -> None:
    """After chunks were deleted: drop the relations, then the entities, that no chunk supports (FR-16)."""
    db.execute(
        delete(GraphRelation).where(
            GraphRelation.user_id == user_id,
            ~exists().where(GraphRelationChunk.relation_id == GraphRelation.relation_id),
        )
    )
    db.execute(
        delete(GraphEntity).where(
            GraphEntity.user_id == user_id,
            ~exists().where(GraphEntityChunk.entity_id == GraphEntity.entity_id),
        )
    )


def affected_entities(db: Session, document_id: int) -> list[int]:
    return list(
        db.scalars(select(GraphEntityChunk.entity_id).where(GraphEntityChunk.document_id == document_id).distinct())
    )


def refresh_descriptions(db: Session, entity_ids: list[int]) -> None:
    """After links were removed: take each entity's description from a mention that still exists,
    so words from a deleted document do not stay behind (no commit)."""
    for entity in db.scalars(select(GraphEntity).where(GraphEntity.entity_id.in_(entity_ids))):
        remaining = db.scalars(
            select(GraphEntityChunk.description)
            .where(GraphEntityChunk.entity_id == entity.entity_id)
            .order_by(GraphEntityChunk.chunk_id)
        ).all()
        # entities saved before mentions kept descriptions have only empty ones: leave them
        replacement = next((d for d in remaining if d), None)
        if replacement and entity.description not in remaining:
            entity.description = replacement
