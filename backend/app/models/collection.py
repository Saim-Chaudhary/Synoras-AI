"""A named group of documents (decisions A41). A document is in at most one; none means "Unsorted"."""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Collection(Base):
    __tablename__ = "collections"
    # one name per user, capitals ignored
    __table_args__ = (Index("uq_collections_user_id_lower_name", "user_id", text("lower(name)"), unique=True),)

    collection_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Every query filters by user_id: a user only ever sees their own collections (BR-1).
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(150))
    description: Mapped[str] = mapped_column(Text, server_default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
