"""The jobs the worker can run. A job gets only ids: it reads the rest from the database."""

import logging

from app.core.config import get_settings
from app.core import clock
from app.db.session import get_session_factory
from app.memory import profile as memory_profile
from app.memory import service as memory_service
from app.memory import store as memory_store
from app.models.document import INDEXED, Document
from app.rag.graph_build import FAILED, PAUSED, PENDING, READY, REBUILD_KEPT, build_graph
from app.rag.indexing import index_document
from app.tracking import analysis as tracking_analysis
from app.tracking import state as tracking_state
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
def build_graph_task(document_id: int, pauses: int = 0, rebuild: bool = False) -> None:
    session_factory, settings = get_session_factory(), get_settings()
    if build_graph(document_id, session_factory, settings, rebuild=rebuild) != PAUSED:
        return
    if pauses >= settings.extraction_max_pauses:
        if rebuild:  # the old graph is untouched and still in use
            _set_graph(session_factory, document_id, READY, REBUILD_KEPT + "Rate limit still reached. Try again later.")
        else:
            _set_graph(session_factory, document_id, FAILED, "Rate limit still reached. Press Retry graph later.")
        return
    build_graph_task.apply_async(
        args=[document_id, pauses + 1, rebuild], countdown=settings.extraction_pause_seconds, retry=False
    )


def _set_graph(session_factory, document_id: int, status: str, error: str | None) -> None:
    with session_factory() as db:
        document = db.get(Document, document_id)
        if document is not None:
            document.graph_status, document.graph_error = status, error
            db.commit()


def queue_graph(document_id: int, session_factory, rebuild: bool = False) -> None:
    _set_graph(session_factory, document_id, PENDING, None)
    try:
        build_graph_task.apply_async(args=[document_id, 0, rebuild], retry=False)
    except Exception:
        logger.exception("Could not queue the graph of document %s", document_id)
        # a rebuild that never started leaves the old graph as it was
        _set_graph(session_factory, document_id, READY if rebuild else FAILED, GRAPH_QUEUE_DOWN)


@celery_app.task(name="memory.extract")
def extract_memories_task(user_id: int, chat_id: int, user_message_id: int) -> None:
    """Read one user message and keep what is worth remembering. Never raises."""
    outcome = memory_service.run_extraction(get_session_factory(), get_settings(), user_id, chat_id, user_message_id)
    # Celery says "succeeded" even when nothing was kept, so say what happened (never any text).
    logger.info("Memory job for message %s: %s", user_message_id, outcome)


@celery_app.task(name="memory.summary")
def memory_summary_task(user_id: int, force: bool = False) -> None:
    """Write the "What Synoras knows about you" paragraph again if needed. Never raises."""
    outcome = memory_profile.run(get_session_factory(), get_settings(), user_id, force)
    logger.info("Memory summary of user %s: %s", user_id, outcome)


@celery_app.task(name="memory.daily_sweep")
def daily_memory_sweep_task() -> None:
    """Once a day: refresh the stored confidence and mark memories that need a check.
    The app does not depend on it (decisions A48): every read does the same check."""
    with get_session_factory()() as db:
        refreshed, marked = memory_store.daily_sweep(db, get_settings(), clock.now())
    logger.info("Daily memory sweep: %s refreshed, %s now need a check", refreshed, marked)


@celery_app.task(name="tracking.analyse")
def tracking_analyse_task(project_id: int, chat_id: int, manual: bool = False) -> None:
    """Read one project chat and store suggestions (decisions A73). Never raises."""
    settings = get_settings()
    outcome, again = tracking_analysis.run(get_session_factory(), settings, project_id, chat_id, manual)
    # Celery says "succeeded" even when the run failed, so say what happened (never any chat text).
    logger.info("Project tracking, chat %s: %s", chat_id, outcome)
    if again is not None:  # not quiet yet, or one retry after a failed run
        tracking_analyse_task.apply_async(args=[project_id, chat_id, manual], countdown=again, retry=False)


@celery_app.task(name="tracking.state")
def project_state_task(project_id: int) -> None:
    """Write the project state again from the accepted facts and the task board. Never raises."""
    outcome = tracking_state.run(get_session_factory(), get_settings(), project_id)
    logger.info("Project state of project %s: %s", project_id, outcome)

