"""Plain similarity search: the chunks whose vectors point most nearly the same way as the question's."""

from dataclasses import dataclass

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.document import INDEXED, Document, DocumentChunk
from app.rag.embeddings import embed_query


@dataclass(frozen=True)
class Hit:
    chunk_id: int
    document_id: int
    file_name: str
    page_no: int | None
    text: str
    score: float  # cosine similarity: 1 = same direction, 0 = unrelated


def search_chunks(db: Session, user_id: int, query: str, top_k: int, settings: Settings) -> list[Hit]:
    """Only the user's own, fully indexed documents of the personal knowledge base (BR-1)."""
    mine = (
        Document.user_id == user_id,
        Document.project_id.is_(None),
        Document.status == INDEXED,
        Document.embedding_model == settings.embedding_model,
    )
    if db.scalar(select(Document.document_id).where(*mine).limit(1)) is None:
        return []  # nothing to search: do not even ask the embedding model

    vector = embed_query(query, settings)
    # The vector index looks at everybody's chunks and the filter then removes other users'.
    # Without this setting a user with few chunks could get fewer results than there are.
    db.execute(text("SET LOCAL hnsw.iterative_scan = strict_order"))
    distance = DocumentChunk.embedding.cosine_distance(vector)
    rows = db.execute(
        select(DocumentChunk, Document.file_name, distance.label("distance"))
        .join(Document, Document.document_id == DocumentChunk.document_id)
        .where(*mine)
        .order_by(distance)
        .limit(top_k)
    ).all()
    return [
        Hit(c.chunk_id, c.document_id, name, c.page_no, c.text, round(1 - float(d), 4))
        for c, name, d in rows
    ]
