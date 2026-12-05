"""The knowledge graph: entities, relations, where each was found, and the extraction log (SDD 5.2).

An entity is stored once per knowledge base (one user, personal or one project) and linked to
every chunk that mentions it. Where this differs from the SDD (decisions A36):
  graph_entities.normalized_name      the name in a standard form, used to merge duplicates
  link tables .document_id            so "what came from this document" needs no extra join
  graph_extraction_log.document_id / note
"""

from datetime import datetime

from pgvector.sqlalchemy import VECTOR
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, false, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.document import EMBEDDING_DIMENSIONS


class GraphEntity(Base):
    __tablename__ = "graph_entities"
    __table_args__ = (
        # one entity per (knowledge base, name, type); "nulls not distinct": no project counts as one
        Index(
            "uq_graph_entities_owner_name_type",
            "user_id",
            "project_id",
            "normalized_name",
            "entity_type",
            unique=True,
            postgresql_nulls_not_distinct=True,
        ),
    )

    entity_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"))
    project_id: Mapped[int | None] = mapped_column(ForeignKey("projects.project_id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(200))
    normalized_name: Mapped[str] = mapped_column(String(200))
    entity_type: Mapped[str] = mapped_column(String(50))
    description: Mapped[str] = mapped_column(Text, server_default="")
    embedding: Mapped[list[float] | None] = mapped_column(VECTOR(EMBEDDING_DIMENSIONS))
    # chunks that mention it + its relations; decides what is shown first (decisions A42)
    importance: Mapped[float] = mapped_column(Float, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class GraphRelation(Base):
    __tablename__ = "graph_relations"
    __table_args__ = (
        Index("uq_graph_relations_ends_type", "source_entity_id", "target_entity_id", "relation_type", unique=True),
        Index("ix_graph_relations_target_entity_id", "target_entity_id"),
        Index("ix_graph_relations_user_id", "user_id"),
    )

    relation_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"))
    project_id: Mapped[int | None] = mapped_column(ForeignKey("projects.project_id", ondelete="CASCADE"))
    source_entity_id: Mapped[int] = mapped_column(ForeignKey("graph_entities.entity_id", ondelete="CASCADE"))
    target_entity_id: Mapped[int] = mapped_column(ForeignKey("graph_entities.entity_id", ondelete="CASCADE"))
    relation_type: Mapped[str] = mapped_column(String(100))  # the label, for example "is part of"
    description: Mapped[str] = mapped_column(Text, server_default="")
    # proposed by the cross-piece linking pass, not stated in one piece of text
    linked: Mapped[bool] = mapped_column(Boolean, server_default=false())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class GraphEntityChunk(Base):
    __tablename__ = "graph_entity_chunks"
    __table_args__ = (
        Index("ix_graph_entity_chunks_chunk_id", "chunk_id"),
        Index("ix_graph_entity_chunks_document_id", "document_id"),
    )

    entity_id: Mapped[int] = mapped_column(ForeignKey("graph_entities.entity_id", ondelete="CASCADE"), primary_key=True)
    chunk_id: Mapped[int] = mapped_column(ForeignKey("document_chunks.chunk_id", ondelete="CASCADE"), primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.document_id", ondelete="CASCADE"))
    # how THIS chunk described the entity, so a deleted document's words can be dropped
    description: Mapped[str] = mapped_column(Text, server_default="")


class GraphRelationChunk(Base):
    __tablename__ = "graph_relation_chunks"
    __table_args__ = (
        Index("ix_graph_relation_chunks_chunk_id", "chunk_id"),
        Index("ix_graph_relation_chunks_document_id", "document_id"),
    )

    relation_id: Mapped[int] = mapped_column(
        ForeignKey("graph_relations.relation_id", ondelete="CASCADE"), primary_key=True
    )
    chunk_id: Mapped[int] = mapped_column(ForeignKey("document_chunks.chunk_id", ondelete="CASCADE"), primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.document_id", ondelete="CASCADE"))


class GraphExtractionLog(Base):
    """One row per chunk per attempt: which model, how long, what it cost, did it work (FR-22).
    The rows stay when a document is deleted (its ids become empty): it is the cost record."""

    __tablename__ = "graph_extraction_log"
    __table_args__ = (Index("ix_graph_extraction_log_document_id", "document_id"),)

    log_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"))
    document_id: Mapped[int | None] = mapped_column(ForeignKey("documents.document_id", ondelete="SET NULL"))
    chunk_id: Mapped[int | None] = mapped_column(ForeignKey("document_chunks.chunk_id", ondelete="SET NULL"))
    complexity: Mapped[str] = mapped_column(String(10))
    model_used: Mapped[str] = mapped_column(String(100))
    response_time: Mapped[float] = mapped_column(Float)
    cost: Mapped[float | None] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(20))  # Success, Retried or Failed
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
