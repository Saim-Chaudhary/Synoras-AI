"""Indexing one document: read the file, cut it into chunks, embed them, save them (FR-15).

Run by the Celery worker (app/workers/tasks.py). Running it again is safe: it first removes the
chunks of an earlier run. The status ends as Indexed, or Failed with a reason the user can read.
Progress is saved after every batch, so the web page can show how far it is.
"""

import logging

from sqlalchemy import delete, update
from sqlalchemy.exc import IntegrityError

from app.core.config import Settings
from app.db.locks import lock_knowledge_base
from app.models.document import FAILED, INDEXED, PROCESSING, Document, DocumentChunk
from app.rag.chunking import split_pages
from app.rag.embeddings import EmbeddingError, embed_chunks
from app.rag.extract import NO_TEXT, ExtractionError, extract_pages
from app.rag.graph_store import remove_unsupported
from app.services.chat_stream_types import SessionFactory

logger = logging.getLogger(__name__)


def _set(session_factory: SessionFactory, document_id: int, **values) -> bool:
    """Change columns of the document. False = it no longer exists (the user deleted it)."""
    with session_factory() as db:
        found = db.execute(update(Document).where(Document.document_id == document_id).values(**values)).rowcount
        db.commit()
        return found > 0


def _remove_chunks(session_factory: SessionFactory, document_id: int) -> None:
    with session_factory() as db:
        document = db.get(Document, document_id)
        if document is not None:
            lock_knowledge_base(db, document.user_id)
        db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document_id))
        if document is not None:
            remove_unsupported(db, document.user_id)  # the graph made from those chunks
        db.commit()


def _fail(session_factory: SessionFactory, document_id: int, reason: str) -> None:
    _remove_chunks(session_factory, document_id)  # half an index would give half answers
    _set(session_factory, document_id, status=FAILED, failure_reason=reason, embedded_count=0)


def index_document(document_id: int, session_factory: SessionFactory, settings: Settings) -> None:
    with session_factory() as db:
        document = db.get(Document, document_id)
        if document is None:
            return  # deleted before the worker got to it
        path, file_type = settings.upload_dir / document.file_path, document.file_type

    try:
        _remove_chunks(session_factory, document_id)
        _set(session_factory, document_id, status=PROCESSING, failure_reason=None, chunk_count=0, embedded_count=0)
        if not path.is_file():
            raise ExtractionError("The uploaded file is missing on the server. Delete it and upload it again.")

        chunks = split_pages(extract_pages(path, file_type), settings.chunk_size, settings.chunk_overlap)
        if not chunks:
            raise ExtractionError(NO_TEXT)
        _set(session_factory, document_id, chunk_count=len(chunks), embedding_model=settings.embedding_model)

        size = max(1, settings.embedding_batch_size)
        for start in range(0, len(chunks), size):
            batch = chunks[start : start + size]
            vectors = embed_chunks([chunk.text for chunk in batch], settings)
            if not _set(session_factory, document_id, embedded_count=start + len(batch)):
                path.unlink(missing_ok=True)  # deleted while we were working (Windows may have kept the file)
                return
            with session_factory() as db:
                db.add_all(
                    DocumentChunk(
                        document_id=document_id,
                        position=chunk.position,
                        page_no=chunk.page_no,
                        text=chunk.text,
                        embedding=vector,
                    )
                    for chunk, vector in zip(batch, vectors, strict=True)
                )
                db.commit()
        _set(session_factory, document_id, status=INDEXED)
    except IntegrityError:
        # the document was deleted between two statements: there is nothing left to index
        logger.info("Document %s was deleted while it was being indexed", document_id)
        path.unlink(missing_ok=True)
    except (ExtractionError, EmbeddingError) as error:
        _fail(session_factory, document_id, str(error))
    except Exception:
        logger.exception("Could not index document %s", document_id)
        _fail(session_factory, document_id, "Something went wrong while indexing. Try Re-index.")
