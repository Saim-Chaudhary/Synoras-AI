"""Shared test setup for tests that need the real database and a working login configuration."""

from contextlib import nullcontext

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.rate_limit import register_attempts
from app.db.session import engine, get_db, get_session_factory
from app.main import app
from app.memory import profile as memory_profile
from app.memory import service as memory_service
from app.services import title_service
from app.tracking import scheduler as tracking_scheduler
from app.tracking import state as tracking_state
from app.workers import monitoring as job_signals

TEST_JWT_SECRET = "test-secret-that-is-long-enough-for-hs256-0123456789"


@pytest.fixture(scope="session")
def database_available() -> bool:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except OperationalError:
        return False


@pytest.fixture
def test_settings() -> Settings:
    return Settings(_env_file=None, jwt_secret=TEST_JWT_SECRET, access_token_expire_minutes=60)


@pytest.fixture
def db_session(database_available):
    """A database session whose changes are ALL undone when the test ends.

    The session works inside an outer transaction. commit() inside the app only releases a
    savepoint, and the final rollback() throws everything away, so tests never leave rows behind.
    """
    if not database_available:
        pytest.skip("PostgreSQL container is not running")
    connection = engine.connect()
    outer_transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        outer_transaction.rollback()
        connection.close()


@pytest.fixture(autouse=True)
def fresh_register_limit():
    """Every test starts with no registrations counted (they all come from one address)."""
    register_attempts.reset()


@pytest.fixture
def queued_memory_jobs() -> list[tuple]:
    """(user_id, chat_id, user_message_id) of every memory job the chat stream asked for."""
    return []


@pytest.fixture
def queued_summaries() -> list[tuple]:
    """(user_id, force, countdown) of every memory summary job that was asked for."""
    return []


@pytest.fixture(autouse=True)
def no_real_summary_queue(monkeypatch, queued_summaries):
    """No test puts a summary job in Redis: asking only records the call, at once."""
    monkeypatch.setattr(memory_profile, "run_in_background", lambda job: job())
    monkeypatch.setattr(memory_profile, "enqueue", lambda *args: queued_summaries.append(args))


@pytest.fixture
def queued_tracking_jobs() -> list[tuple]:
    """(project_id, chat_id, countdown) of every project tracking job the chat stream asked for."""
    return []


@pytest.fixture
def queued_states() -> list[tuple]:
    """(project_id, countdown) of every project state job that was asked for."""
    return []


@pytest.fixture(autouse=True)
def no_real_tracking_queue(monkeypatch, queued_tracking_jobs, queued_states):
    """No test puts a project tracking job in Redis: asking only records the call, at once."""
    monkeypatch.setattr(tracking_scheduler, "run_in_background", lambda job: job())
    monkeypatch.setattr(tracking_scheduler, "enqueue", lambda *args: queued_tracking_jobs.append(args))
    monkeypatch.setattr(tracking_state, "run_in_background", lambda job: job())
    monkeypatch.setattr(tracking_state, "enqueue", lambda *args: queued_states.append(args))


@pytest.fixture(autouse=True)
def no_job_log(monkeypatch):
    """A test that runs a Celery task must not write job_runs rows into the database for real:
    the signals get a session factory that cannot open (they only log a warning then)."""

    def closed():
        raise RuntimeError("job log is off in tests")

    monkeypatch.setattr(job_signals, "get_session_factory", lambda: closed)


@pytest.fixture
def client(db_session, test_settings, monkeypatch, queued_memory_jobs):
    """A test client whose app uses the rolled-back session and the test settings.

    A streamed answer opens its own session, so the "new session" factory is replaced too:
    it hands out the same rolled-back session (and does not close it).
    """
    # The chat title job normally runs in its own thread. Tests share one database session, which
    # two threads must not use at once, so here the job runs immediately instead.
    monkeypatch.setattr(title_service, "run_in_background", lambda job: job())
    # Same for memory: the job runs at once, and "queueing" only records the call (no Redis in tests).
    monkeypatch.setattr(memory_service, "run_in_background", lambda job: job())
    monkeypatch.setattr(memory_service, "enqueue", lambda *args: queued_memory_jobs.append(args))
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_session_factory] = lambda: (lambda: nullcontext(db_session))
    yield TestClient(app)
    app.dependency_overrides.clear()
