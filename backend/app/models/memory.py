"""Memory tables (SDD 5.2; FR-5 to FR-10). Where they differ from the SDD, see decisions A47 to A55.

Every row belongs to a user, and every query filters by user_id (BR-1, BR-14).
"""

from datetime import datetime

from pgvector.sqlalchemy import VECTOR
from sqlalchemy import Boolean, CheckConstraint, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.document import EMBEDDING_DIMENSIONS

ACTIVE = "active"
NEEDS_CHECK = "needs_check"
ARCHIVED = "archived"
STATUSES = (ACTIVE, NEEDS_CHECK, ARCHIVED)
TYPES = ("stable", "slow", "fast")
REASONS = ("created", "edited", "confirmed", "conflict_resolved", "restored")
RESOLUTIONS = ("keep_old", "use_new", "keep_both")


class Memory(Base):
    __tablename__ = "memories"
    __table_args__ = (
        CheckConstraint("type IN ('stable', 'slow', 'fast')", name="type_valid"),
        CheckConstraint("status IN ('active', 'needs_check', 'archived')", name="status_valid"),
        CheckConstraint("confidence >= 0 AND confidence <= 1", name="confidence_range"),
        Index("ix_memories_user_id_status", "user_id", "status"),
        Index(
            "ix_memories_embedding",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    memory_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"))
    text: Mapped[str] = mapped_column(Text)
    type: Mapped[str] = mapped_column(String(10))  # stable, slow or fast: how quickly it goes stale
    category: Mapped[str] = mapped_column(String(50))  # free label: identity, preference, project, plan...
    # Stored 0 to 1. The truth is always computed from last_confirmed_at (memory/decay.py); this
    # column is refreshed by the daily job and is only a convenience for reports.
    confidence: Mapped[float] = mapped_column(Float, server_default="1")
    last_confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), server_default=ACTIVE)
    # Empty when the user added it by hand (or the chat or message was deleted later).
    source_chat_id: Mapped[int | None] = mapped_column(ForeignKey("chats.chat_id", ondelete="SET NULL"))
    source_message_id: Mapped[int | None] = mapped_column(ForeignKey("messages.message_id", ondelete="SET NULL"))
    embedding: Mapped[list[float]] = mapped_column(VECTOR(EMBEDDING_DIMENSIONS))


class MemoryVersion(Base):
    """A snapshot of a memory after one event, so the history is a timeline and no text is lost.
    (The SDD kept only the OLD text; here the old text is simply the row before.)"""

    __tablename__ = "memory_versions"
    __table_args__ = (
        CheckConstraint(
            "reason IN ('created', 'edited', 'confirmed', 'conflict_resolved', 'restored')", name="reason_valid"
        ),
        Index("ix_memory_versions_memory_id", "memory_id"),
    )

    version_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    memory_id: Mapped[int] = mapped_column(ForeignKey("memories.memory_id", ondelete="CASCADE"))
    text: Mapped[str] = mapped_column(Text)
    type: Mapped[str] = mapped_column(String(10))
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str] = mapped_column(String(30))


class MemoryConflict(Base):
    __tablename__ = "memory_conflicts"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'resolved')", name="status_valid"),
        CheckConstraint(
            "resolution IS NULL OR resolution IN ('keep_old', 'use_new', 'keep_both')", name="resolution_valid"
        ),
        CheckConstraint("new_type IN ('stable', 'slow', 'fast')", name="new_type_valid"),
        Index("ix_memory_conflicts_user_id_status", "user_id", "status"),
    )

    conflict_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"))
    existing_memory_id: Mapped[int] = mapped_column(ForeignKey("memories.memory_id", ondelete="CASCADE"))
    new_text: Mapped[str] = mapped_column(Text)
    new_type: Mapped[str] = mapped_column(String(10))
    new_category: Mapped[str] = mapped_column(String(50))
    source_chat_id: Mapped[int | None] = mapped_column(ForeignKey("chats.chat_id", ondelete="SET NULL"))
    source_message_id: Mapped[int | None] = mapped_column(ForeignKey("messages.message_id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(20), server_default="pending")
    resolution: Mapped[str | None] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MemoryRecheck(Base):
    """Which memories were already asked about ("is this still true?") in which chat, so the
    limit per chat holds and the same memory is not asked twice."""

    __tablename__ = "memory_rechecks"

    chat_id: Mapped[int] = mapped_column(ForeignKey("chats.chat_id", ondelete="CASCADE"), primary_key=True)
    memory_id: Mapped[int] = mapped_column(ForeignKey("memories.memory_id", ondelete="CASCADE"), primary_key=True)
    asked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class MessageMemory(Base):
    """The memories a reply used (SDD 5.2 message_memories)."""

    __tablename__ = "message_memories"

    message_id: Mapped[int] = mapped_column(ForeignKey("messages.message_id", ondelete="CASCADE"), primary_key=True)
    memory_id: Mapped[int] = mapped_column(ForeignKey("memories.memory_id", ondelete="CASCADE"), primary_key=True)


class MemorySummaryText(Base):
    """The paragraph "What Synoras knows about you", one per user (decisions A70)."""

    __tablename__ = "memory_summaries"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True)
    text: Mapped[str] = mapped_column(Text, server_default="")  # empty = nothing to show
    generated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    memory_count: Mapped[int] = mapped_column(Integer, server_default="0")
    source_hash: Mapped[str] = mapped_column(String(64), server_default="")  # of all sources: did anything change?
    sources: Mapped[dict] = mapped_column(JSONB, server_default="{}")  # {memory id: fingerprint}: is it still true?
    pending: Mapped[bool] = mapped_column(Boolean, server_default="false")  # a job is on its way
    queued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
