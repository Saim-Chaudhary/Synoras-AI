"""The Celery side of memory: the jobs exist, the daily one is scheduled, and queueing is safe."""

import pytest

from app.memory import service
from app.workers import tasks
from app.workers.celery_app import celery_app
from tests.chat_helpers import chat_settings


def test_the_jobs_are_registered_and_the_daily_one_is_scheduled():
    assert "memory.extract" in celery_app.tasks and "memory.daily_sweep" in celery_app.tasks
    entry = celery_app.conf.beat_schedule["memory-daily-sweep"]
    assert entry["task"] == "memory.daily_sweep"
    assert str(entry["schedule"].hour) == "{3}" and str(entry["schedule"].minute) == "{0}"


def test_the_job_is_queued_in_the_background_with_only_ids(monkeypatch):
    sent = []
    monkeypatch.setattr(tasks.extract_memories_task, "apply_async", lambda **kw: sent.append(kw))
    monkeypatch.setattr(service, "run_in_background", lambda job: job())
    monkeypatch.setattr(service, "enabled", lambda factory, user_id: True)
    service.start_extraction(lambda: None, chat_settings(), 1, 2, 3)
    assert sent == [{"args": [1, 2, 3], "retry": False}]


def test_nothing_is_queued_when_memory_is_off_or_has_no_provider(monkeypatch):
    sent = []
    monkeypatch.setattr(tasks.extract_memories_task, "apply_async", lambda **kw: sent.append(kw))
    monkeypatch.setattr(service, "run_in_background", lambda job: job())
    monkeypatch.setattr(service, "enabled", lambda factory, user_id: False)
    service.start_extraction(lambda: None, chat_settings(), 1, 2, 3)
    no_provider = chat_settings()
    no_provider.memory_extraction_provider = ""
    monkeypatch.setattr(service, "enabled", lambda factory, user_id: True)
    service.start_extraction(lambda: None, no_provider, 1, 2, 3)
    assert sent == []


def test_a_broken_queue_never_raises(monkeypatch):
    def down(**kw):
        raise ConnectionError("Redis is down")

    monkeypatch.setattr(tasks.extract_memories_task, "apply_async", down)
    monkeypatch.setattr(service, "run_in_background", lambda job: job())
    monkeypatch.setattr(service, "enabled", lambda factory, user_id: True)
    service.start_extraction(lambda: None, chat_settings(), 1, 2, 3)  # no exception


def test_the_extraction_task_never_raises(monkeypatch):
    def broken(*args):
        raise RuntimeError("boom")

    monkeypatch.setattr(service, "_extract", broken)
    assert service.run_extraction(lambda: None, chat_settings(), 1, 2, 3) == "failed"
