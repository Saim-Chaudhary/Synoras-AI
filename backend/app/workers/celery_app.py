"""The Celery application: jobs are put in Redis, and a separate worker process runs them.

Start the worker (from backend/). On Windows Celery needs the "solo" pool:

    uv run celery -A app.workers.celery_app worker --pool=solo --loglevel=info

The daily memory job needs the clock (beat). `worker --beat` does NOT work on Windows, so the clock
is a second program, started in a second terminal:

    uv run celery -A app.workers.celery_app beat --loglevel=info

Or skip beat and run the job by hand, or from Windows Task Scheduler once a day:

    uv run python -m app.workers.run_daily_memory_sweep
"""

from celery import Celery
from celery.schedules import crontab

from app.core.config import get_settings

celery_app = Celery("synoras", broker=get_settings().redis_url, include=["app.workers.tasks", "app.workers.monitoring"])
celery_app.conf.update(
    task_ignore_result=True,  # the result is written to the database, not kept by Celery
    broker_connection_retry_on_startup=True,
    # If Redis is down, an upload must say so quickly instead of waiting.
    broker_transport_options={"socket_connect_timeout": 3, "max_retries": 0},
    # Beat (the clock) sends this job every day at 03:00 UTC. If the worker was off, nothing is lost:
    # memory confidence is computed from dates, so the next read is correct anyway.
    beat_schedule={
        "memory-daily-sweep": {"task": "memory.daily_sweep", "schedule": crontab(hour=3, minute=0)},
    },
)
