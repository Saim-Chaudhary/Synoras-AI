"""Task mode: one row per task and one row per agent step (FR-22, BR-6; decisions A89).

No message text is stored here, only a short title and the short text of each subtask (both
replaced when they look like a secret). The answer itself is an ordinary row in `messages`.

  chat deleted / account deleted   the rows go with it (ON DELETE CASCADE)
  message deleted (regenerate)     the link is emptied, the log stays (so the daily limit counts it)
"""

from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, Float, ForeignKey, Index, Integer, String, false, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AgentRun(Base):
    __tablename__ = "agent_runs"
    __table_args__ = (
        CheckConstraint("status IN ('running', 'done', 'partial', 'failed', 'cancelled')", name="status_valid"),
        Index("ix_agent_runs_user_id_started_at", "user_id", "started_at"),
        Index("ix_agent_runs_chat_id", "chat_id"),
    )

    run_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"))
    chat_id: Mapped[int] = mapped_column(ForeignKey("chats.chat_id", ondelete="CASCADE"))
    user_message_id: Mapped[int | None] = mapped_column(ForeignKey("messages.message_id", ondelete="SET NULL"))
    message_id: Mapped[int | None] = mapped_column(  # the saved answer
        ForeignKey("messages.message_id", ondelete="SET NULL"), index=True
    )
    title: Mapped[str] = mapped_column(String(100))  # the start of the request
    status: Mapped[str] = mapped_column(String(20), server_default="running")
    reason: Mapped[str | None] = mapped_column(String(300))  # why it did not finish
    plan: Mapped[list] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))  # [{number, title, question}]
    local_only: Mapped[bool] = mapped_column(Boolean, server_default=false())
    cancel_requested: Mapped[bool] = mapped_column(Boolean, server_default=false())  # the Stop button
    model_calls: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    seconds: Mapped[float | None] = mapped_column(Float)
    cost: Mapped[float | None] = mapped_column(Float)  # estimated, US dollars
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AgentStep(Base):
    __tablename__ = "agent_steps"
    __table_args__ = (
        CheckConstraint("agent IN ('planner', 'web_search', 'researcher', 'reviewer', 'responder')", name="agent_valid"),
        CheckConstraint("status IN ('success', 'retried', 'failed', 'cancelled')", name="status_valid"),
        Index("ix_agent_steps_run_id_position", "run_id", "position"),
    )

    step_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("agent_runs.run_id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(Integer)  # 1, 2, 3 ... in the order the steps ran
    agent: Mapped[str] = mapped_column(String(20))
    subtask_no: Mapped[int | None] = mapped_column(Integer)  # empty for the planner and the responder
    subtask: Mapped[str] = mapped_column(String(200))
    complexity: Mapped[str] = mapped_column(String(10))  # Low, Medium or High
    tier: Mapped[str | None] = mapped_column(String(20))  # the tier that ran (last tried if it failed)
    model: Mapped[str | None] = mapped_column(String(100))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    seconds: Mapped[float] = mapped_column(Float)
    tokens_in: Mapped[int | None] = mapped_column(Integer)
    tokens_out: Mapped[int | None] = mapped_column(Integer)
    cost: Mapped[float | None] = mapped_column(Float)
    retries: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    status: Mapped[str] = mapped_column(String(20))
    note: Mapped[str | None] = mapped_column(String(500))  # fallbacks, review result
    error: Mapped[str | None] = mapped_column(String(300))
