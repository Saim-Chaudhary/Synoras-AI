"""Helpers for the project tracking tests: messages with chosen times, a fake analysis model and a
fake state writer. No real model is called."""

from contextlib import nullcontext
from datetime import timedelta

import pytest

from app.core.config import Settings
from app.models.chat import Message
from app.routing.types import ModelCallError
from app.tracking import analysis, state
from tests.memory_helpers import START, fake_clock  # noqa: F401  (fixture re-used by the tracking tests)


def add_messages(db, chat_id: int, turns: list[tuple[str, str]], minutes_ago: float = 30) -> list[int]:
    """Put messages straight into a chat. They were written `minutes_ago` before the fake clock's now."""
    ids = []
    for index, (sender, text) in enumerate(turns):
        message = Message(chat_id=chat_id, sender=sender, text=text, created_at=START - timedelta(minutes=minutes_ago - index * 0.1))
        db.add(message)
        db.flush()
        ids.append(message.message_id)
    db.commit()
    return ids


def item(kind: str, text: str, evidence: str, task_id: int | None = None) -> analysis.Item:
    return analysis.Item(kind=kind, text=text, task_id=task_id, evidence=evidence)


class FakeAnalysis:
    """Stands in for the model call of analysis.ask()."""

    def __init__(self):
        self.suggestions: list[analysis.Item] = []
        self.digest = "They talked about the database."
        self.error: Exception | None = None
        self.prompts: list[str] = []

    def __call__(self, user_text: str, settings: Settings) -> analysis.Analysis:
        self.prompts.append(user_text)
        if self.error:
            raise self.error
        return analysis.Analysis(digest=self.digest, suggestions=self.suggestions)


@pytest.fixture
def ask(monkeypatch):
    fake = FakeAnalysis()
    monkeypatch.setattr(analysis, "ask", fake)
    return fake


class FakeStateWriter:
    """Stands in for state.ask_sections(): returns what the test set, and remembers what it was shown."""

    def __init__(self):
        self.sections: state.Sections | None = None
        self.shown: list[tuple[list, list]] = []

    def __call__(self, facts, tasks, settings, retry_note=""):
        self.shown.append(([f.text for f in facts], [t.title for t in tasks]))
        return self.sections


@pytest.fixture
def writer(monkeypatch):
    fake = FakeStateWriter()
    monkeypatch.setattr(state, "ask_sections", fake)
    return fake


def rate_limit() -> ModelCallError:
    return ModelCallError("rate_limited", "limit reached")


def project_chat_id(client, headers, project_id: int) -> int:
    response = client.post(f"/projects/{project_id}/chats", headers=headers)
    assert response.status_code == 201, response.text
    return response.json()["chat_id"]


def run_now(db_session, settings, project_id, chat_id, manual=False):
    """Run the analysis the way the worker does, with the test's database session."""
    return analysis.run(lambda: nullcontext(db_session), settings, project_id, chat_id, manual)
