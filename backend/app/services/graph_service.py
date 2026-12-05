"""The user's knowledge graph as the panel draws it (FR-28). Only the user's own data (BR-27)."""

from collections import defaultdict

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.document import Document
from app.models.graph import GraphEntity, GraphEntityChunk, GraphRelation


def _documents_of(db: Session, entity_ids: list[int]) -> dict[int, list[str]]:
    """The file names each entity comes from."""
    names: dict[int, list[str]] = defaultdict(list)
    rows = db.execute(
        select(GraphEntityChunk.entity_id, Document.file_name)
        .join(Document, Document.document_id == GraphEntityChunk.document_id)
        .where(GraphEntityChunk.entity_id.in_(entity_ids))
        .distinct()
        .order_by(Document.file_name)
    )
    for entity_id, file_name in rows:
        names[entity_id].append(file_name)
    return names


def _node(entity: GraphEntity, documents: list[str]) -> dict:
    return {
        "entity_id": entity.entity_id,
        "name": entity.name,
        "entity_type": entity.entity_type,
        "description": entity.description,
        "documents": documents,
    }


def user_graph(db: Session, user_id: int, limit: int) -> dict:
    """At most `limit` entities of the personal knowledge base, the most connected first, with
    the relations between them. `total_entities` says how many there are in all."""
    mine = (GraphEntity.user_id == user_id, GraphEntity.project_id.is_(None))
    ends = (
        select(GraphRelation.source_entity_id.label("entity_id")).where(GraphRelation.user_id == user_id)
    ).union_all(
        select(GraphRelation.target_entity_id).where(GraphRelation.user_id == user_id)
    ).subquery()
    degree = select(ends.c.entity_id, func.count().label("links")).group_by(ends.c.entity_id).subquery()

    entities = db.scalars(
        select(GraphEntity)
        .outerjoin(degree, degree.c.entity_id == GraphEntity.entity_id)
        .where(*mine)
        .order_by(func.coalesce(degree.c.links, 0).desc(), GraphEntity.entity_id)
        .limit(limit)
    ).all()
    ids = [entity.entity_id for entity in entities]
    documents = _documents_of(db, ids)
    relations = db.scalars(
        select(GraphRelation)
        .where(
            GraphRelation.user_id == user_id,
            GraphRelation.source_entity_id.in_(ids),
            GraphRelation.target_entity_id.in_(ids),
        )
        .order_by(GraphRelation.relation_id)
    ).all()
    return {
        "entities": [_node(e, documents.get(e.entity_id, [])) for e in entities],
        "relations": relations,
        "total_entities": db.scalar(select(func.count()).select_from(GraphEntity).where(*mine)),
    }


def entity_detail(db: Session, user_id: int, entity_id: int) -> dict | None:
    """One entity, or None when it does not exist or belongs to somebody else."""
    entity = db.scalar(select(GraphEntity).where(GraphEntity.entity_id == entity_id, GraphEntity.user_id == user_id))
    if entity is None:
        return None
    return _node(entity, _documents_of(db, [entity_id]).get(entity_id, []))
