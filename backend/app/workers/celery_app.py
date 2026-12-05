"""The Celery application: jobs are put in Redis, and a separate worker process runs them.

Start the worker (from backend/). On Windows Celery needs the "solo" pool:

    uv run celery -A app.workers.celery_app worker --pool=solo --loglevel=info
"""

from celery import Celery

from app.core.config import get_settings

celery_app = Celery("synoras", broker=get_settings().redis_url, include=["app.workers.tasks"])
celery_app.conf.update(
    task_ignore_result=True,  # the result is written to the database, not kept by Celery
    broker_connection_retry_on_startup=True,
    # If Redis is down, an upload must say so quickly instead of waiting.
    broker_transport_options={"socket_connect_timeout": 3, "max_retries": 0},
)
