"""Celery signals: every job run is written to job_runs, every failure to error_events (FR-26).

A job that handles its own problem (a document that could not be read is marked Failed) counts as
a successful run here; "failed" means the job itself crashed.
"""

import logging

from celery.signals import task_failure, task_postrun, task_prerun

from app.admin import monitoring
from app.db.session import get_session_factory

logger = logging.getLogger(__name__)


@task_prerun.connect
def started(task_id=None, task=None, **_):
    try:
        monitoring.job_started(get_session_factory(), task_id, task.name)
    except Exception:
        logger.warning("Could not record the start of a job", exc_info=True)


@task_failure.connect
def failed(task_id=None, exception=None, sender=None, **_):
    try:
        monitoring.job_finished(get_session_factory(), task_id, "failed", exception)
    except Exception:
        logger.warning("Could not record a failed job", exc_info=True)
    monitoring.record_error(get_session_factory(), "task", getattr(sender, "name", "unknown job"), exception)


@task_postrun.connect
def finished(task_id=None, state=None, **_):
    status = {"SUCCESS": "success", "RETRY": "retry"}.get(state, "failed")
    try:
        monitoring.job_finished(get_session_factory(), task_id, status)
    except Exception:
        logger.warning("Could not record the end of a job", exc_info=True)
