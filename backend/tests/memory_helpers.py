"""Helpers shared by the memory tests: a fake clock, a fake embedder with hand-made vectors, fake
model answers, and a way to put memories straight into the database. No real model is called."""

from datetime import datetime, timedelta, timezone

import pytest

from app.core import clock as clock_module
from app.core.clock import get_now
from app.main import app
from app.memory import extraction
from app.models.memory import Memory, MemoryVersion
from app.rag import embeddings

START = datetime(2026, 1, 1, 9, 0, tzinfo=timezone.utc)
DIMENSIONS = 768


class FakeClock:
    def __init__(self):
        self.value = START

    def now(self) -> datetime:
        return self.value

    def advance(self, days: float) -> None:
        self.value += timedelta(days=days)


@pytest.fixture
def fake_clock(monkeypatch):
    """The app's clock, set by the test. advance(days) moves it forward: nobody waits for days."""
    fake = FakeClock()
    monkeypatch.setattr(clock_module, "now", fake.now)
    app.dependency_overrides[get_now] = fake.now
    return fake


def unit(index: int) -> list[float]:
    vector = [0.0] * DIMENSIONS
    vector[index] = 1.0
    return vector


def near(index: int, similarity: float) -> list[float]:
    """A unit vector whose cosine similarity to unit(index) is exactly `similarity`."""
    vector = [0.0] * DIMENSIONS
    vector[index] = similarity
    vector[index + 100] = (1 - similarity**2) ** 0.5
    return vector


class FakeEmbedder:
    """Looks the vector up by the text (the "search_document: " / "search_query: " label is cut off).
    A text nobody prepared gets its own unused direction, so it is similar to nothing."""

    def __init__(self):
        self.vectors: dict[str, list[float]] = {}
        self.calls: list[str] = []
        self.error: Exception | None = None
        self._spare = 300

    def embed_documents(self, texts):
        if self.error:
            raise self.error
        result = []
        for text in texts:
            plain = text.split(": ", 1)[1] if text.startswith(("search_document: ", "search_query: ")) else text
            self.calls.append(plain)
            if plain not in self.vectors:
                self.vectors[plain] = unit(self._spare)
                self._spare += 1
            result.append(self.vectors[plain])
        return result


@pytest.fixture
def embedder(monkeypatch):
    fake = FakeEmbedder()
    monkeypatch.setattr(embeddings, "build_model", lambda settings: fake)
    return fake


class FakeModel:
    """Stands in for the two memory model calls."""

    def __init__(self):
        self.candidates: list[extraction.Candidate] = []
        self.candidate_error: Exception | None = None
        self.verdict: str | None = "contradicts"
        self.candidate_calls: list[list[tuple[str, str]]] = []
        self.verdict_calls: list[tuple[str, str]] = []

    def ask_candidates(self, context, settings):
        self.candidate_calls.append(context)
        if self.candidate_error:
            raise self.candidate_error
        return self.candidates

    def ask_verdict(self, existing, new, settings):
        self.verdict_calls.append((existing, new))
        return self.verdict


@pytest.fixture
def model(monkeypatch):
    fake = FakeModel()
    monkeypatch.setattr(extraction, "ask_candidates", fake.ask_candidates)
    monkeypatch.setattr(extraction, "ask_verdict", fake.ask_verdict)
    return fake


def candidate(text: str, kind: str = "slow", category: str = "preference", evidence: str = "") -> extraction.Candidate:
    return extraction.Candidate(text=text, type=kind, category=category, evidence=evidence)


def add_memory(
    db, user_id, text, kind="slow", vector=None, confirmed=None, status="active", category="preference", chat_id=None,
    message_id=None,
) -> Memory:
    """Put a memory straight into the database (as if saved earlier)."""
    when = confirmed or START
    memory = Memory(
        user_id=user_id, text=text, type=kind, category=category, confidence=1.0, last_confirmed_at=when,
        created_at=when, updated_at=when, status=status, embedding=vector or unit(0), source_chat_id=chat_id,
        source_message_id=message_id,
    )
    db.add(memory)
    db.flush()
    db.add(MemoryVersion(memory_id=memory.memory_id, text=text, type=kind, changed_at=when, reason="created"))
    db.commit()
    return memory


def user_id_of(client, headers) -> int:
    return client.get("/auth/me", headers=headers).json()["user_id"]
