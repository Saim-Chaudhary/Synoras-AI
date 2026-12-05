"""Uploaded documents and their chunks (SDD 5.2; FR-14 to FR-16).

Where this differs from the SDD data dictionary (decisions A35):
  documents.failure_reason    why indexing failed (the SDD has no column for it)
  documents.chunk_count / embedded_count   how far indexing is, for the progress bar
  documents.embedding_model   which model made the vectors: vectors of two models cannot be compared
  document_chunks.position    the order of the pieces inside the document
  documents.graph_error       why the knowledge graph stopped
"""

from datetime import datetime

from pgvector.sqlalchemy import VECTOR
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

EMBEDDING_DIMENSIONS = 768  # the size of nomic-embed-text; must match migration 0005

PROCESSING = "Processing"
INDEXED = "Indexed"
FAILED = "Failed"


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint("status IN ('Processing', 'Indexed', 'Failed')", name="status_valid"),
        CheckConstraint("file_type IN ('PDF', 'TXT', 'MD')", name="file_type_valid"),
        CheckConstraint("graph_status IN ('Pending', 'Extracting', 'Ready', 'Failed')", name="graph_status_valid"),
        Index("ix_documents_user_id_project_id", "user_id", "project_id"),
        Index("ix_documents_collection_id", "collection_id"),
        Index("ix_documents_user_id_file_hash", "user_id", "file_hash"),
    )

    document_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Every query filters by user_id: a user only ever sees their own documents (BR-1).
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"))
    # Empty = the personal knowledge base. Project uploads come later (FR-14).
    project_id: Mapped[int | None] = mapped_column(ForeignKey("projects.project_id", ondelete="CASCADE"))
    # Empty = "Unsorted". Deleting a collection empties it (decisions A41).
    collection_id: Mapped[int | None] = mapped_column(ForeignKey("collections.collection_id", ondelete="SET NULL"))
    # SHA-256 of the file, to refuse the same file twice. Empty only if an old file could not be read.
    file_hash: Mapped[str | None] = mapped_column(String(64))
    file_name: Mapped[str] = mapped_column(String(200))  # the name the user's file had
    file_path: Mapped[str] = mapped_column(String(255))  # where it is, inside the upload folder
    file_type: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(20), server_default=PROCESSING)
    failure_reason: Mapped[str | None] = mapped_column(Text)
    chunk_count: Mapped[int] = mapped_column(Integer, server_default="0")
    embedded_count: Mapped[int] = mapped_column(Integer, server_default="0")
    embedding_model: Mapped[str | None] = mapped_column(String(100))
    # The knowledge graph is built after indexing and never changes `status`. Empty = not started.
    graph_status: Mapped[str | None] = mapped_column(String(20))  # Pending, Extracting, Ready, Failed
    graph_error: Mapped[str | None] = mapped_column(Text)
    graph_built_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DocumentChunk(Base):
    __tablename__ = "document_chunks"
    __table_args__ = (
        Index("ix_document_chunks_document_id", "document_id"),
        # HNSW: a fast "nearest vectors" index. cosine = compare the direction of two vectors.
        Index(
            "ix_document_chunks_embedding",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    chunk_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.document_id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(Integer)
    page_no: Mapped[int | None] = mapped_column(Integer)  # only PDFs have pages
    text: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float]] = mapped_column(VECTOR(EMBEDDING_DIMENSIONS))
    # When the entities of this chunk were saved. Empty = still to do (this makes extraction resumable).
    extracted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # A rebuild puts its result here and swaps it in only when every chunk has one.
    pending_extraction: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
