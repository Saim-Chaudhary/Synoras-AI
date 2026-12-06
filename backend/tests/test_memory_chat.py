"""Memory in chat: what is given to the model, the stream event, the link to the reply, and the
promise that memory never breaks or slows an answer."""

from datetime import timedelta

import pytest
from sqlalchemy import select

from app.memory import service
from app.models.memory import Memory, MessageMemory
from app.routing.types import Tier
from tests.chat_helpers import FakeChat, chat_settings, models, names, register_user, send  # noqa: F401
from tests.memory_helpers import START, add_memory, embedder, fake_clock, near, unit, user_id_of  # noqa: F401

pytestmark = pytest.mark.integration

QUESTION = "hello, what tea do I like?"  # rated Low: runs on the local fake


@pytest.fixture
def test_settings():
    return chat_settings()


@pytest.fixture
def alice(client):
    headers = register_user(client, "alice-chat-mem@example.com")
    return headers, user_id_of(client, headers)


@pytest.fixture
def chat_id(client, alice):
    return client.post("/chats", headers=alice[0]).json()["chat_id"]


@pytest.fixture
def fake(models):
    chat = FakeChat()
    models[Tier.LOCAL] = chat
    return chat


@pytest.fixture(autouse=True)
def _clock(fake_clock):
    pass


def system_prompt(fake_chat) -> str:
    return fake_chat.stream_calls[0][0]["content"]


def ask(client, headers, chat_id, text=QUESTION):
    status, events = send(client, headers, chat_id, text)
    assert status == 200
    return events


def test_a_fitting_memory_is_given_to_the_model_and_reported(client, alice, chat_id, fake, embedder, db_session):
    headers, uid = alice
    tea = add_memory(db_session, uid, "The user likes green tea", "slow", near(1, 0.9))
    embedder.vectors[QUESTION] = unit(1)
    events = ask(client, headers, chat_id)
    prompt = system_prompt(fake)
    assert "What you know about the user" in prompt and "The user likes green tea" in prompt
    assert "Do not mention memory" in prompt
    assert names(events)[:2] == ["start", "memories_used"]
    used = dict(events)["memories_used"]["memories"]
    assert used == [{"memory_id": tea.memory_id, "text": "The user likes green tea"}]
    # the reply stores which memories it used (message_memories)
    message_id = dict(events)["done"]["message_id"]
    rows = db_session.scalars(select(MessageMemory).where(MessageMemory.message_id == message_id)).all()
    assert [r.memory_id for r in rows] == [tea.memory_id]


def test_top_k_closest_only(client, alice, chat_id, fake, embedder, db_session, test_settings):
    headers, uid = alice
    test_settings.memory_top_k = 2
    embedder.vectors[QUESTION] = unit(1)
    for rank, similarity in enumerate([0.99, 0.9, 0.8, 0.7]):
        add_memory(db_session, uid, f"fact {rank}", "slow", near(1, similarity))
    ask(client, headers, chat_id)
    prompt = system_prompt(fake)
    assert "fact 0" in prompt and "fact 1" in prompt and "fact 2" not in prompt and "fact 3" not in prompt


def test_only_active_memories_above_the_threshold_are_used(client, alice, chat_id, fake, embedder, db_session, fake_clock):
    headers, uid = alice
    embedder.vectors[QUESTION] = unit(1)
    add_memory(db_session, uid, "good fact", "slow", near(1, 0.9))
    add_memory(db_session, uid, "stale fact", "fast", near(1, 0.99), confirmed=START - timedelta(days=100))  # not confirmed for 100 days
    add_memory(db_session, uid, "marked fact", "slow", near(1, 0.98), status="needs_check")
    add_memory(db_session, uid, "archived fact", "slow", near(1, 0.97), status="archived")
    events = ask(client, headers, chat_id)
    prompt = system_prompt(fake)
    assert "good fact" in prompt
    for hidden in ("stale fact", "marked fact", "archived fact"):
        assert hidden not in prompt
    assert [m["text"] for m in dict(events)["memories_used"]["memories"]] == ["good fact"]


def test_another_users_memories_are_never_used(client, alice, chat_id, fake, embedder, db_session):
    headers, _ = alice
    other = user_id_of(client, register_user(client, "bob-chat-mem@example.com"))
    add_memory(db_session, other, "bob's secret fact", "slow", near(1, 0.99))
    embedder.vectors[QUESTION] = unit(1)
    events = ask(client, headers, chat_id)
    assert "bob's secret fact" not in system_prompt(fake) and "memories_used" not in names(events)


def test_memory_off_injects_nothing_and_queues_nothing(client, alice, chat_id, fake, embedder, db_session, queued_memory_jobs):
    headers, uid = alice
    add_memory(db_session, uid, "The user likes green tea", "slow", near(1, 0.9))
    embedder.vectors[QUESTION] = unit(1)
    client.patch("/settings/memory", json={"enabled": False}, headers=headers)
    events = ask(client, headers, chat_id)
    assert "What you know about the user" not in system_prompt(fake)
    assert "memories_used" not in names(events)
    assert queued_memory_jobs == []
    assert embedder.calls == []  # not even an embedding call


def test_no_memories_means_no_embedding_call(client, alice, chat_id, fake, embedder):
    headers, _ = alice
    events = ask(client, headers, chat_id)
    assert embedder.calls == []  # saves an Ollama call per message
    assert names(events) == ["start", "token", "token", "done"]  # the stream looks exactly as before


def test_the_stream_of_a_user_with_memories_keeps_every_old_event(client, alice, chat_id, fake, embedder, db_session):
    headers, uid = alice
    add_memory(db_session, uid, "The user likes green tea", "slow", near(1, 0.9))
    embedder.vectors[QUESTION] = unit(1)
    events = ask(client, headers, chat_id)
    assert names(events) == ["start", "memories_used", "token", "token", "done"]


def test_an_embedding_failure_does_not_break_the_reply(client, alice, chat_id, fake, embedder, db_session):
    headers, uid = alice
    add_memory(db_session, uid, "The user likes green tea", "slow", unit(1))
    embedder.error = ConnectionError("ollama is down")
    events = ask(client, headers, chat_id)
    assert names(events) == ["start", "token", "token", "done"]
    assert "What you know about the user" not in system_prompt(fake)


def test_a_finished_reply_queues_one_extraction_job(client, alice, chat_id, fake, db_session, queued_memory_jobs):
    headers, uid = alice
    events = ask(client, headers, chat_id)
    assert len(queued_memory_jobs) == 1
    user_id, chat, user_message_id = queued_memory_jobs[0]
    assert (user_id, chat) == (uid, chat_id) and user_message_id == dict(events)["start"]["user_message_id"]


def test_a_queue_that_fails_does_not_break_the_chat(client, alice, chat_id, fake, monkeypatch):
    headers, _ = alice

    def redis_is_down(*args):
        raise ConnectionError("Redis is down")

    monkeypatch.setattr(service, "enqueue", redis_is_down)
    events = ask(client, headers, chat_id)
    assert names(events)[-1] == "done"


def test_no_provider_queues_nothing(client, alice, chat_id, fake, test_settings, queued_memory_jobs):
    headers, _ = alice
    test_settings.memory_extraction_provider = ""
    ask(client, headers, chat_id)
    assert queued_memory_jobs == []


def test_deleting_a_memory_does_not_break_old_chats(client, alice, chat_id, fake, embedder, db_session):
    headers, uid = alice
    tea = add_memory(db_session, uid, "The user likes green tea", "slow", near(1, 0.9))
    embedder.vectors[QUESTION] = unit(1)
    ask(client, headers, chat_id)
    tea_id = tea.memory_id
    client.delete(f"/memories/{tea_id}", headers=headers)
    assert client.get(f"/chats/{chat_id}", headers=headers).status_code == 200
    # only this memory's links (the dev database may hold other rows)
    assert db_session.scalars(select(MessageMemory).where(MessageMemory.memory_id == tea_id)).all() == []


# ---------- the relevance floor (decisions A57) ----------


def test_a_relevant_memory_passes_the_floor(client, alice, chat_id, fake, embedder, db_session):
    headers, uid = alice
    add_memory(db_session, uid, "The user likes green tea", "slow", near(1, 0.6))  # above the 0.55 floor
    embedder.vectors[QUESTION] = unit(1)
    events = ask(client, headers, chat_id)
    assert "The user likes green tea" in system_prompt(fake)
    assert [m["text"] for m in dict(events)["memories_used"]["memories"]] == ["The user likes green tea"]


def test_an_unrelated_memory_is_filtered_and_nothing_is_injected(client, alice, chat_id, fake, embedder, db_session, caplog):
    headers, uid = alice
    add_memory(db_session, uid, "The user likes green tea", "slow", near(1, 0.2))  # below the floor
    add_memory(db_session, uid, "The user studies HCI", "slow", near(1, 0.3))
    embedder.vectors[QUESTION] = unit(1)
    with caplog.at_level("INFO", logger="app.memory.store"):
        events = ask(client, headers, chat_id)
    assert "What you know about the user" not in system_prompt(fake)  # no block at all
    assert "memories_used" not in names(events)
    assert names(events) == ["start", "token", "token", "done"]
    assert any("relevance floor" in r.message and "2 found" in r.message for r in caplog.records)  # one short line to tune it


def test_only_what_passed_is_injected_and_reported(client, alice, chat_id, fake, embedder, db_session):
    headers, uid = alice
    good = add_memory(db_session, uid, "The user likes green tea", "slow", near(1, 0.9))
    add_memory(db_session, uid, "The user studies HCI", "slow", near(1, 0.2))
    embedder.vectors[QUESTION] = unit(1)
    events = ask(client, headers, chat_id)
    prompt = system_prompt(fake)
    assert "green tea" in prompt and "HCI" not in prompt
    assert dict(events)["memories_used"]["memories"] == [{"memory_id": good.memory_id, "text": "The user likes green tea"}]
    message_id = dict(events)["done"]["message_id"]
    saved = db_session.scalars(select(MessageMemory).where(MessageMemory.message_id == message_id)).all()
    assert [row.memory_id for row in saved] == [good.memory_id]  # and message_memories, too
    shown = client.get(f"/chats/{chat_id}", headers=headers).json()["messages"][1]["memories_used"]
    assert [m["memory_id"] for m in shown] == [good.memory_id]


def test_a_floor_of_zero_keeps_the_old_behaviour(client, alice, chat_id, fake, embedder, db_session, test_settings):
    headers, uid = alice
    test_settings.memory_min_relevance = 0
    add_memory(db_session, uid, "The user studies HCI", "slow", near(1, 0.05))  # almost unrelated
    embedder.vectors[QUESTION] = unit(1)
    events = ask(client, headers, chat_id)
    assert "The user studies HCI" in system_prompt(fake) and "memories_used" in names(events)


def test_the_floor_can_be_raised(client, alice, chat_id, fake, embedder, db_session, test_settings):
    headers, uid = alice
    test_settings.memory_min_relevance = 0.7
    add_memory(db_session, uid, "medium fact", "slow", near(1, 0.6))
    add_memory(db_session, uid, "close fact", "slow", near(1, 0.8))
    embedder.vectors[QUESTION] = unit(1)
    ask(client, headers, chat_id)
    prompt = system_prompt(fake)
    assert "close fact" in prompt and "medium fact" not in prompt


def test_the_floor_is_not_a_new_way_around_the_other_rules(client, alice, chat_id, fake, embedder, db_session):
    headers, uid = alice
    add_memory(db_session, uid, "archived fact", "slow", near(1, 0.99), status="archived")
    add_memory(db_session, uid, "needs a check", "slow", near(1, 0.99), status="needs_check")
    embedder.vectors[QUESTION] = unit(1)
    events = ask(client, headers, chat_id)
    assert "memories_used" not in names(events)
