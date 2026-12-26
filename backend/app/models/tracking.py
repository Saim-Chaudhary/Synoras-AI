"""Project tracking tables (decisions A72 to A78): what happened in the chats of a project.

Nothing here is read by the model until the user accepts it. The flow:
  chat messages -> project_suggestions (pending) -> accepted -> project_facts / the task board
  project_facts + tasks -> project_state (the short text added to every chat of THAT project)

Every row belongs to a project, and a project belongs to one user, so deleting the project or the
user deletes these rows too (ON DELETE CASCADE). Every query goes through an owned project.
"""

from datetime import datetime

from pgvector.sqlalchemy import VECTOR
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.document import EMBEDDING_DIMENSIONS

SUGGESTION_KINDS = ("task_done", "task_new", "decision", "tech", "solution", "note")
FACT_KINDS = ("decision", "tech", "solution", "note")  # the kinds that become project_facts
PENDING, ACCEPTED, REJECTED = "pending", "accepted", "rejected"
SUGGESTION_STATUSES = (PENDING, ACCEPTED, REJECTED)

PAYLOAD_MAX = 300  # characters of one suggestion or fact: one short sentence
EVIDENCE_MAX = 300


class ProjectChatDigest(Base):
    """Where the analysis of one project chat stopped, and a short memory of what it read."""

    __tablename__ = "project_chat_digests"

    chat_id: Mapped[int] = mapped_column(ForeignKey("chats.chat_id", ondelete="CASCADE"), primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.project_id", ondelete="CASCADE"), index=True)
    last_message_id: Mapped[int] = mapped_column(Integer, server_default="0")  # analysed up to here
    digest: Mapped[str] = mapped_column(Text, server_default="")  # a few sentences of what was read
    analysed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    queued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # a job is on its way
    retries: Mapped[int] = mapped_column(Integer, server_default="0")  # failed runs since the last good one


class ProjectSuggestion(Base):
    __tablename__ = "project_suggestions"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('task_done', 'task_new', 'decision', 'tech', 'solution', 'note')", name="kind_valid"
        ),
        CheckConstraint("status IN ('pending', 'accepted', 'rejected')", name="status_valid"),
        # The same idea is never stored twice, so a rejected one cannot come back.
        UniqueConstraint("project_id", "content_hash", name="uq_project_suggestions_project_hash"),
        Index("ix_project_suggestions_project_status", "project_id", "status"),
    )

    suggestion_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.project_id", ondelete="CASCADE"))
    chat_id: Mapped[int | None] = mapped_column(ForeignKey("chats.chat_id", ondelete="SET NULL"))
    kind: Mapped[str] = mapped_column(String(20))
    payload: Mapped[str] = mapped_column(String(PAYLOAD_MAX))
    task_id: Mapped[int | None] = mapped_column(ForeignKey("tasks.task_id", ondelete="SET NULL"))
    evidence: Mapped[str] = mapped_column(String(EVIDENCE_MAX))  # words copied from the chat
    evidence_message_id: Mapped[int | None] = mapped_column(Integer)  # the message that holds them
    status: Mapped[str] = mapped_column(String(20), server_default=PENDING)
    content_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ProjectFact(Base):
    """An accepted decision, tool, solution or note: part of the living project state."""

    __tablename__ = "project_facts"
    __table_args__ = (
        CheckConstraint("kind IN ('decision', 'tech', 'solution', 'note')", name="kind_valid"),
        Index("ix_project_facts_project_id", "project_id"),
    )

    fact_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.project_id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(20))
    text: Mapped[str] = mapped_column(String(PAYLOAD_MAX))
    source_chat_id: Mapped[int | None] = mapped_column(ForeignKey("chats.chat_id", ondelete="SET NULL"))
    edited: Mapped[bool] = mapped_column(Boolean, server_default="false")
    # made only when a project has many facts and the relevant ones have to be chosen
    embedding: Mapped[list[float] | None] = mapped_column(VECTOR(EMBEDDING_DIMENSIONS), deferred=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ProjectState(Base):
    """The generated "where is this project" text, one per project. Made only from accepted facts
    and the task board, never from raw chats."""

    __tablename__ = "project_state"

    project_id: Mapped[int] = mapped_column(ForeignKey("projects.project_id", ondelete="CASCADE"), primary_key=True)
    sections: Mapped[dict] = mapped_column(JSONB, server_default="{}")  # built, left, decisions, tech
    method: Mapped[str] = mapped_column(String(10), server_default="plain")  # "model" or "plain" (made in code)
    generated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source_hash: Mapped[str] = mapped_column(String(64), server_default="")
    pending: Mapped[bool] = mapped_column(Boolean, server_default="false")  # a job is on its way
    queued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ProjectTrackingRun(Base):
    """One reading of a chat by the model. Counts toward the daily limit and keeps a failed run visible."""

    __tablename__ = "project_tracking_runs"
    __table_args__ = (Index("ix_project_tracking_runs_user_id_started_at", "user_id", "started_at"),)

    run_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"))
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.project_id", ondelete="CASCADE"), index=True)
    chat_id: Mapped[int | None] = mapped_column(Integer)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    outcome: Mapped[str] = mapped_column(String(20))  # ok, rate_limited, failed
    suggested: Mapped[int] = mapped_column(Integer, server_default="0")  # new suggestions stored
