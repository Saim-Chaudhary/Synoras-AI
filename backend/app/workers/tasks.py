"""The jobs the worker can run. A job gets only ids: it reads the rest from the database."""

from app.core.config import get_settings
from app.db.session import get_session_factory
from app.rag.indexing import index_document
from app.workers.celery_app import celery_app


@celery_app.task(name="documents.index")
def index_document_task(document_id: int) -> None:
    index_document(document_id, get_session_factory(), get_settings())
