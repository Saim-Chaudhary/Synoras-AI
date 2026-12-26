"""Recording background jobs and errors, and the facts on the System page (SRS FR-26).

What is recorded never contains anything a user wrote: a job keeps its name, status, time and the
KIND of error (the class name); an error keeps the route or job and the kind. Exception messages
are left out on purpose, because they can quote the request (a database error quotes the values).
"""

import logging
import shutil
from collections.abc import Callable

import httpx
import redis
from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from app.core import clock
from app.core.config import Settings
from app.models.admin import ErrorEvent, JobRun
from app.routing import log as routing_log
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)

KEEP_ERRORS = 1000
KEEP_JOBS = 1000


def _trim(db: Session, model, column, keep: int) -> None:
    """Delete everything older than the newest `keep` rows."""
    oldest_kept = db.scalar(select(column).order_by(column.desc()).offset(keep - 1).limit(1))
    if oldest_kept is not None:
        db.execute(delete(model).where(column < oldest_kept))


def record_error(session_factory: Callable, source: str, location: str, error: BaseException) -> None:
    """Never raises: recording an error must not cause another one."""
    try:
        with session_factory() as db:
            db.add(ErrorEvent(source=source, location=location[:200], message=type(error).__name__[:200], created_at=clock.now()))
            db.flush()
            _trim(db, ErrorEvent, ErrorEvent.event_id, KEEP_ERRORS)
            db.commit()
    except Exception:
        logger.warning("Could not record an error", exc_info=True)


def job_started(session_factory: Callable, task_id: str, task_name: str) -> None:
    with session_factory() as db:
        db.add(JobRun(task_id=task_id, task_name=task_name[:100], status="running", started_at=clock.now()))
        db.flush()
        _trim(db, JobRun, JobRun.job_id, KEEP_JOBS)
        db.commit()


def job_finished(session_factory: Callable, task_id: str, status: str, error: BaseException | None = None) -> None:
    with session_factory() as db:
        row = db.scalar(select(JobRun).where(JobRun.task_id == task_id).order_by(JobRun.job_id.desc()).limit(1))
        if row is None:
            return
        if row.status != "failed":  # the "finished" signal comes after the "failed" one
            row.status = status
        if error is not None:
            row.error = type(error).__name__[:200]
        row.seconds = round((clock.now() - row.started_at).total_seconds(), 3)
        db.commit()


# ---------- probes: each answers quickly and never raises ----------


def redis_queue_length(settings: Settings) -> int | None:
    """Jobs waiting in the queue. None: Redis cannot be reached."""
    try:
        client = redis.Redis.from_url(settings.redis_url, socket_connect_timeout=1, socket_timeout=1)
        return int(client.llen("celery"))
    except (redis.RedisError, ValueError):
        return None


def worker_online() -> bool:
    try:
        return bool(celery_app.control.ping(timeout=1.0))
    except Exception:
        return False


def ollama_models(settings: Settings) -> list[str] | None:
    """The installed models. None: Ollama cannot be reached."""
    try:
        response = httpx.get(f"{settings.ollama_base_url.rstrip('/')}/api/tags", timeout=2)
        response.raise_for_status()
        return sorted(m["name"] for m in response.json().get("models", []))
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return None


def database_ok(db: Session) -> bool:
    try:
        db.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


def disk(settings: Settings) -> tuple[int, int] | None:
    """(free, total) bytes of the drive that holds the uploads folder."""
    folder = settings.upload_dir
    while not folder.exists() and folder != folder.parent:
        folder = folder.parent
    try:
        usage = shutil.disk_usage(folder)
    except OSError:
        return None
    return usage.free, usage.total


def system_status(db: Session, settings: Settings) -> dict:
    queue = redis_queue_length(settings)
    models = ollama_models(settings)
    space = disk(settings)
    jobs = list(db.scalars(select(JobRun).order_by(JobRun.job_id.desc()).limit(50)))
    errors = list(db.scalars(select(ErrorEvent).order_by(ErrorEvent.event_id.desc()).limit(50)))
    counts: dict[str, int] = {}
    for job in jobs:
        counts[job.status] = counts.get(job.status, 0) + 1
    today = clock.now().date()
    usage = routing_log.summary(db, None, settings, routing_log.Filters(date_from=today, date_to=today))

    def configured(key, model: str) -> bool:
        return bool(key.get_secret_value() and model)

    return {
        "worker_online": queue is not None and worker_online(),  # without Redis the ping would hang
        "queue_length": queue,
        "database": database_ok(db),
        "redis": queue is not None,
        "ollama": models is not None,
        "ollama_models": models or [],
        "groq_configured": configured(settings.groq_api_key, settings.groq_model),
        "openrouter_configured": configured(settings.openrouter_api_key, settings.openrouter_model),
        "tavily_configured": bool(settings.tavily_api_key.get_secret_value()),
        "disk_free_bytes": space[0] if space else None,
        "disk_total_bytes": space[1] if space else None,
        "calls_today": usage["calls"],
        "cost_today": usage["total_cost"],
        "job_counts": counts,
        "jobs": jobs,
        "errors": errors,
        "users_total": db.scalar(text("SELECT count(*) FROM users")),
    }
