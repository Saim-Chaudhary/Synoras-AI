"""The jobs the worker can run. A job gets only ids: it reads the rest from the database."""

import logging

from app.core.config import get_settings
from app.db.session import get_session_factory
from app.models.document import INDEXED, Document
from app.rag.graph_build import FAILED, PAUSED, PENDING, build_graph
from app.rag.indexing import index_document
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)

GRAPH_QUEUE_DOWN = "The graph job could not be queued. Check that Redis is running, then press Retry graph."


@celery_app.task(name="documents.index")
def index_document_task(document_id: int) -> None:
    session_factory = get_session_factory()
    index_document(document_id, session_factory, get_settings())
    with session_factory() as db:
        document = db.get(Document, document_id)
        indexed = document is not None and document.status == INDEXED
    if indexed:
        queue_graph(document_id, session_factory)  # searchable already; the graph comes next


@celery_app.task(name="documents.graph")
def build_graph_task(document_id: int, pauses: int = 0) -> None:
    session_factory, settings = get_session_factory(), get_settings()
    if build_graph(document_id, session_factory, settings) != PAUSED:
        return
    if pauses >= settings.extraction_max_pauses:
        _set_graph(session_factory, document_id, FAILED, "The free limit stayed full. Press Retry graph later.")
        return
    build_graph_task.apply_async(
        args=[document_id, pauses + 1], countdown=settings.extraction_pause_seconds, retry=False
    )


def _set_graph(session_factory, document_id: int, status: str, error: str | None) -> None:
    with session_factory() as db:
        document = db.get(Document, document_id)
        if document is not None:
            document.graph_status, document.graph_error = status, error
            db.commit()


def queue_graph(document_id: int, session_factory) -> None:
    _set_graph(session_factory, document_id, PENDING, None)
    try:
        build_graph_task.apply_async(args=[document_id], retry=False)
    except Exception:
        logger.exception("Could not queue the graph of document %s", document_id)
        _set_graph(session_factory, document_id, FAILED, GRAPH_QUEUE_DOWN)
