"""Administration and monitoring tables (SRS FR-25, FR-26, BR-26).

None of them holds anything a user wrote. admin_actions, job_runs and error_events are the
system's own logs: they have no foreign key to users on purpose, so the record of what an
administrator did stays after an account is deleted (only its number remains).
"""

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class PasswordResetToken(Base):
    """A single-use, one-hour link to set a new password. Only the hash of the token is stored."""

    __tablename__ = "password_reset_tokens"
    __table_args__ = (Index("ix_password_reset_tokens_user_id", "user_id"),)

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AdminAction(Base):
    """Who did what to whom, and when (BR-26)."""

    __tablename__ = "admin_actions"

    action_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    admin_id: Mapped[int | None] = mapped_column(Integer)  # empty: done from the command line
    target_user_id: Mapped[int] = mapped_column(Integer)
    action: Mapped[str] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class JobRun(Base):
    """One run of a background job, written by Celery signals."""

    __tablename__ = "job_runs"
    __table_args__ = (Index("ix_job_runs_task_id", "task_id"),)

    job_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    task_id: Mapped[str] = mapped_column(String(100))
    task_name: Mapped[str] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(20))  # running, success, failed, retry
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    seconds: Mapped[float | None] = mapped_column(Float)
    error: Mapped[str | None] = mapped_column(String(200))  # the kind of error, never its message


class ErrorEvent(Base):
    """An unhandled API error or a failed job: where and what kind, nothing from the request."""

    __tablename__ = "error_events"

    event_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source: Mapped[str] = mapped_column(String(10))  # api or task
    location: Mapped[str] = mapped_column(String(200))  # the route or the task name
    message: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
