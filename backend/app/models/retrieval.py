"""What a reply from the knowledge base used: its sources and the part of the graph (FR-17, G13).

Kept as one row per reply (decisions A38). It stores ids, file names and page numbers, never
the document text, so deleting a document leaves no copy of its words behind.
"""

from sqlalchemy import ForeignKey, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class MessageRetrieval(Base):
    __tablename__ = "message_retrievals"

    message_id: Mapped[int] = mapped_column(
        ForeignKey("messages.message_id", ondelete="CASCADE"), primary_key=True, autoincrement=False
    )
    mode: Mapped[str] = mapped_column(String(20))  # "graph", "similarity" or "none"
    sources: Mapped[list] = mapped_column(JSONB)  # [{number, document_id, chunk_id, file_name, page_no, cited}]
    entity_ids: Mapped[list] = mapped_column(JSONB)
    relation_ids: Mapped[list] = mapped_column(JSONB)
    # the entities closest to the question (the others were reached through relations)
    seed_ids: Mapped[list] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
