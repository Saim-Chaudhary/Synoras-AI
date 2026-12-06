"""Run the daily memory sweep once, without Celery (fallback to `--beat`).

    uv run python -m app.workers.run_daily_memory_sweep

Safe to run any time and as often as you like: it only recomputes from dates.
"""

from app.workers.tasks import daily_memory_sweep_task

if __name__ == "__main__":
    daily_memory_sweep_task()
    print("Memory sweep done.")
