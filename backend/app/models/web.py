"""Web searches, and the extra things kept with a reply (decisions A96).

web_searches holds NO words that were searched, only their length: it is the log and the daily
limit. The query and the links that the user sees are kept with the message in message_extras.
"""

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Float, ForeignKey, Index, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class WebSearch(Base):
    __tablename__ = "web_searches"
    __table_args__ = (
        CheckConstraint("status IN ('ok', 'failed', 'rate_limited')", name="status_valid"),
        Index("ix_web_searches_user_id_created_at", "user_id", "created_at"),
        Index("ix_web_searches_chat_id", "chat_id"),
    )

    search_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"))
    chat_id: Mapped[int] = mapped_column(ForeignKey("chats.chat_id", ondelete="CASCADE"))
    message_id: Mapped[int | None] = mapped_column(  # the reply that used it
        ForeignKey("messages.message_id", ondelete="SET NULL"), index=True
    )
    run_id: Mapped[int | None] = mapped_column(ForeignKey("agent_runs.run_id", ondelete="CASCADE"), index=True)
    query_length: Mapped[int] = mapped_column(Integer)
    result_count: Mapped[int] = mapped_column(Integer)
    credits: Mapped[int] = mapped_column(Integer)
    seconds: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class MessageExtra(Base):
    __tablename__ = "message_extras"

    message_id: Mapped[int] = mapped_column(
        ForeignKey("messages.message_id", ondelete="CASCADE"), primary_key=True, autoincrement=False
    )
    web: Mapped[dict | None] = mapped_column(JSONB)  # {queries, results: [{number, title, url, domain}], searches, note}
    plan: Mapped[dict | None] = mapped_column(JSONB)  # {project_name, tasks: [{title, description}], project_id}
