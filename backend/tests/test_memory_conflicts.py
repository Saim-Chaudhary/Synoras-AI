"""Resolving a memory conflict: keep old, use new, keep both. The user always decides."""

import pytest
from sqlalchemy import select

from app.models.memory import Memory, MemoryConflict
from tests.chat_helpers import register_user
from tests.memory_helpers import START, add_memory, embedder, fake_clock, unit, user_id_of  # noqa: F401

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
def _env(embedder, fake_clock):
    pass


@pytest.fixture
def alice(client):
    headers = register_user(client, "alice-conf@example.com")
    return headers, user_id_of(client, headers)


@pytest.fixture
def bob(client):
    headers = register_user(client, "bob-conf@example.com")
    return headers, user_id_of(client, headers)


@pytest.fixture
def conflict(db_session, alice, fake_clock):
    """A stored memory (confirmed long ago) and a pending conflict about it."""
    _, uid = alice
    old = add_memory(db_session, uid, "The user lives in Lahore", "slow", unit(1))
    fake_clock.advance(100)
    row = MemoryConflict(
        user_id=uid, existing_memory_id=old.memory_id, new_text="The user lives in Karachi", new_type="fast",
        new_category="plan", status="pending", created_at=fake_clock.value,
    )
    db_session.add(row)
    db_session.commit()
    return old, row


def resolve(client, headers, conflict_id, resolution):
    return client.post(f"/memories/conflicts/{conflict_id}/resolve", json={"resolution": resolution}, headers=headers)


def test_the_pending_list_shows_both_texts(client, alice, conflict):
    headers, _ = alice
    [item] = client.get("/memories/conflicts", headers=headers).json()
    assert (item["existing_text"], item["new_text"], item["status"]) == ("The user lives in Lahore", "The user lives in Karachi", "pending")
    assert client.get("/memories/conflicts?status=resolved", headers=headers).json() == []


def test_keep_old_changes_no_text_and_confirms_it(client, alice, conflict, db_session, fake_clock):
    headers, uid = alice
    old, row = conflict
    result = resolve(client, headers, row.conflict_id, "keep_old").json()
    assert (result["status"], result["resolution"]) == ("resolved", "keep_old")
    assert result["resolved_at"] is not None
    memory = client.get("/memories", headers=headers).json()
    assert [m["text"] for m in memory] == ["The user lives in Lahore"]
    assert memory[0]["confidence"] == 1.0  # the user's choice counts as a confirmation
    assert client.get("/memories/conflicts", headers=headers).json() == []


def test_use_new_replaces_the_text_and_keeps_the_old_one_in_the_history(client, alice, conflict, fake_clock):
    headers, _ = alice
    old, row = conflict
    assert resolve(client, headers, row.conflict_id, "use_new").status_code == 200
    [memory] = client.get("/memories", headers=headers).json()
    assert memory["text"] == "The user lives in Karachi" and memory["type"] == "fast" and memory["category"] == "plan"
    assert memory["confidence"] == 1.0 and memory["last_confirmed_at"] == fake_clock.value.isoformat().replace("+00:00", "Z")
    history = client.get(f"/memories/{old.memory_id}/versions", headers=headers).json()
    assert [(v["reason"], v["text"]) for v in history] == [
        ("conflict_resolved", "The user lives in Karachi"),
        ("created", "The user lives in Lahore"),  # the old text is still there
    ]
    # the new text was embedded again, so searches find it
    assert "The user lives in Karachi" in embedder_calls(client)


def embedder_calls(client):
    from app.rag import embeddings

    return embeddings.build_model(None).calls


def test_keep_both_keeps_the_old_memory_and_adds_the_new_one(client, alice, conflict, db_session):
    headers, uid = alice
    old, row = conflict
    assert resolve(client, headers, row.conflict_id, "keep_both").status_code == 200
    texts = sorted(m["text"] for m in client.get("/memories", headers=headers).json())
    assert texts == ["The user lives in Karachi", "The user lives in Lahore"]
    new = db_session.scalar(select(Memory).where(Memory.user_id == uid, Memory.text == "The user lives in Karachi"))
    assert new.memory_id != old.memory_id and new.status == "active" and new.type == "fast"
    assert [v["reason"] for v in client.get(f"/memories/{new.memory_id}/versions", headers=headers).json()] == ["created"]


def test_a_conflict_is_resolved_only_once(client, alice, conflict):
    headers, _ = alice
    _, row = conflict
    assert resolve(client, headers, row.conflict_id, "keep_old").status_code == 200
    assert resolve(client, headers, row.conflict_id, "use_new").status_code == 409
    assert client.get("/memories/conflicts?status=resolved", headers=headers).json()[0]["resolution"] == "keep_old"


def test_a_bad_choice_is_refused(client, alice, conflict):
    headers, _ = alice
    _, row = conflict
    assert resolve(client, headers, row.conflict_id, "delete_everything").status_code == 422
    assert resolve(client, headers, 999999, "keep_old").status_code == 404


def test_a_failed_embedding_changes_nothing(client, alice, conflict, db_session, embedder):
    headers, _ = alice
    old, row = conflict
    embedder.error = ConnectionError("ollama is down")
    assert resolve(client, headers, row.conflict_id, "use_new").status_code == 503
    db_session.expire_all()
    assert db_session.get(Memory, old.memory_id).text == "The user lives in Lahore"
    assert db_session.get(MemoryConflict, row.conflict_id).status == "pending"


def test_another_user_cannot_see_or_resolve_my_conflict(client, alice, bob, conflict, db_session):
    b_headers, _ = bob
    _, row = conflict
    assert client.get("/memories/conflicts", headers=b_headers).json() == []
    for choice in ("keep_old", "use_new", "keep_both"):
        assert resolve(client, b_headers, row.conflict_id, choice).status_code == 404
    db_session.expire_all()
    assert db_session.get(MemoryConflict, row.conflict_id).status == "pending"


def test_deleting_the_memory_removes_its_conflicts(client, alice, conflict, db_session):
    headers, _ = alice
    old, row = conflict
    client.delete(f"/memories/{old.memory_id}", headers=headers)
    assert client.get("/memories/conflicts", headers=headers).json() == []
