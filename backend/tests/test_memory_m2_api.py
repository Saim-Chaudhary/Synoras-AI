"""Stage M2-0 endpoints: memories_used in the chat history, /memories/summary, /memories/activity."""

from datetime import timedelta

import pytest

from app.models.chat import Chat, Message
from app.models.memory import MemoryConflict
from app.routing.types import Tier
from tests.chat_helpers import FakeChat, chat_settings, models, register_user, send  # noqa: F401
from tests.memory_helpers import START, add_memory, embedder, fake_clock, near, unit, user_id_of  # noqa: F401

pytestmark = pytest.mark.integration


@pytest.fixture
def test_settings():
    return chat_settings()


@pytest.fixture
def alice(client):
    headers = register_user(client, "alice-m2@example.com")
    return headers, user_id_of(client, headers)


@pytest.fixture
def bob(client):
    headers = register_user(client, "bob-m2@example.com")
    return headers, user_id_of(client, headers)


def chat_with_message(db, user_id):
    chat = Chat(user_id=user_id, title="t")
    db.add(chat)
    db.flush()
    message = Message(chat_id=chat.chat_id, sender="user", text="hi")
    db.add(message)
    db.commit()
    return chat.chat_id, message.message_id


# ---------- memories_used after a reload ----------


def test_the_chat_history_returns_the_memories_each_reply_used(client, alice, models, embedder, fake_clock, db_session):
    headers, uid = alice
    models[Tier.LOCAL] = FakeChat()
    chat_id = client.post("/chats", headers=headers).json()["chat_id"]
    assert send(client, headers, chat_id, "hello first")[0] == 200  # no memories exist yet
    first = add_memory(db_session, uid, "The user likes green tea", "slow", near(1, 0.9))
    add_memory(db_session, uid, "The user likes cricket", "slow", near(1, 0.8))
    embedder.vectors["hello, what do I like?"] = unit(1)
    assert send(client, headers, chat_id, "hello, what do I like?")[0] == 200

    messages = client.get(f"/chats/{chat_id}", headers=headers).json()["messages"]
    assert [m["sender"] for m in messages] == ["user", "assistant", "user", "assistant"]
    assert messages[0]["memories_used"] == [] and messages[1]["memories_used"] == [] and messages[2]["memories_used"] == []
    used = messages[3]["memories_used"]
    assert used[0]["memory_id"] == first.memory_id
    assert {u["text"] for u in used} == {"The user likes green tea", "The user likes cricket"}


def test_an_old_chat_without_memories_still_loads(client, alice, db_session):
    headers, uid = alice
    chat_id, _ = chat_with_message(db_session, uid)
    [message] = client.get(f"/chats/{chat_id}", headers=headers).json()["messages"]
    assert message["memories_used"] == []


def test_a_deleted_memory_disappears_from_the_history(client, alice, models, embedder, fake_clock, db_session):
    headers, uid = alice
    models[Tier.LOCAL] = FakeChat()
    tea = add_memory(db_session, uid, "The user likes green tea", "slow", near(1, 0.9))
    embedder.vectors["hello tea"] = unit(1)
    chat_id = client.post("/chats", headers=headers).json()["chat_id"]
    send(client, headers, chat_id, "hello tea")
    client.delete(f"/memories/{tea.memory_id}", headers=headers)
    messages = client.get(f"/chats/{chat_id}", headers=headers).json()["messages"]
    assert messages[1]["memories_used"] == []


# ---------- /memories/summary ----------


def test_the_summary_counts_each_state(client, alice, bob, db_session, fake_clock):
    headers, uid = alice
    other = bob[1]
    add_memory(db_session, uid, "active one", "slow", unit(1))
    add_memory(db_session, uid, "active two", "stable", unit(2))
    add_memory(db_session, uid, "old fast", "fast", unit(3), confirmed=START - timedelta(days=60))  # too old: needs a check
    add_memory(db_session, uid, "archived", "slow", unit(4), status="archived")
    kept = add_memory(db_session, uid, "kept", "slow", unit(5))
    db_session.add(
        MemoryConflict(
            user_id=uid, existing_memory_id=kept.memory_id, new_text="x", new_type="slow", new_category="c",
            status="pending", created_at=START,
        )
    )
    db_session.add(
        MemoryConflict(
            user_id=uid, existing_memory_id=kept.memory_id, new_text="y", new_type="slow", new_category="c",
            status="resolved", resolution="keep_old", created_at=START, resolved_at=START,
        )
    )
    add_memory(db_session, other, "bob's", "fast", unit(6), confirmed=START - timedelta(days=60))
    db_session.commit()
    assert client.get("/memories/summary", headers=headers).json() == {
        "active": 3, "needs_check": 1, "archived": 1, "pending_conflicts": 1,
    }
    # only my own numbers
    assert client.get("/memories/summary", headers=bob[0]).json() == {
        "active": 0, "needs_check": 1, "archived": 0, "pending_conflicts": 0,
    }


def test_the_summary_moves_with_the_clock_and_with_every_action(client, alice, fake_clock, embedder):
    headers, _ = alice
    first = client.post("/memories", json={"text": "exam soon", "type": "fast"}, headers=headers).json()["memory_id"]
    client.post("/memories", json={"text": "likes tea", "type": "stable"}, headers=headers)

    def counts():
        return client.get("/memories/summary", headers=headers).json()

    assert counts()["active"] == 2
    fake_clock.advance(40)  # the fast one passes its half-life, the stable one does not
    assert (counts()["active"], counts()["needs_check"]) == (1, 1)
    client.post(f"/memories/{first}/confirm", headers=headers)
    assert (counts()["active"], counts()["needs_check"]) == (2, 0)
    client.patch(f"/memories/{first}", json={"status": "archived"}, headers=headers)
    assert (counts()["active"], counts()["archived"]) == (1, 1)
    client.delete(f"/memories/{first}", headers=headers)
    assert (counts()["active"], counts()["archived"]) == (1, 0)


def test_the_summary_needs_a_login(client):
    assert client.get("/memories/summary").status_code == 401
    assert client.get("/memories/activity?chat_id=1&message_id=1").status_code == 401


# ---------- /memories/activity ----------


def test_activity_lists_what_a_message_produced(client, alice, db_session):
    headers, uid = alice
    chat_id, message_id = chat_with_message(db_session, uid)
    saved = add_memory(db_session, uid, "The user lives in Lahore", "slow", unit(1), chat_id=chat_id, message_id=message_id)
    second = Message(chat_id=chat_id, sender="user", text="another")
    db_session.add(second)
    db_session.commit()
    add_memory(db_session, uid, "from another message", "slow", unit(2), chat_id=chat_id, message_id=second.message_id)
    add_memory(db_session, uid, "added by hand", "slow", unit(3))
    old = add_memory(db_session, uid, "The user likes tea", "slow", unit(4))
    db_session.add_all([
        MemoryConflict(user_id=uid, existing_memory_id=old.memory_id, new_text="The user dislikes tea", new_type="slow",
                       new_category="preference", source_chat_id=chat_id, source_message_id=message_id,
                       status="pending", created_at=START),
        MemoryConflict(user_id=uid, existing_memory_id=old.memory_id, new_text="resolved already", new_type="slow",
                       new_category="preference", source_chat_id=chat_id, source_message_id=message_id,
                       status="resolved", resolution="keep_old", created_at=START, resolved_at=START),
    ])
    db_session.commit()
    body = client.get(f"/memories/activity?chat_id={chat_id}&message_id={message_id}", headers=headers).json()
    assert body["saved"] == [{"memory_id": saved.memory_id, "text": "The user lives in Lahore"}]
    assert [c["new_text"] for c in body["conflicts"]] == ["The user dislikes tea"]
    assert body["conflicts"][0]["existing_memory_id"] == old.memory_id


def test_activity_is_empty_while_nothing_was_made(client, alice, db_session):
    headers, uid = alice
    chat_id, message_id = chat_with_message(db_session, uid)
    assert client.get(f"/memories/activity?chat_id={chat_id}&message_id={message_id}", headers=headers).json() == {
        "saved": [], "conflicts": [],
    }
    assert client.get("/memories/activity?chat_id=999999&message_id=999999", headers=headers).json() == {
        "saved": [], "conflicts": [],
    }


def test_activity_never_shows_another_users_chat_or_message(client, alice, bob, db_session):
    a_headers, a_id = alice
    b_headers, b_id = bob
    chat_id, message_id = chat_with_message(db_session, a_id)
    add_memory(db_session, a_id, "Alice's secret", "slow", unit(1), chat_id=chat_id, message_id=message_id)
    old = add_memory(db_session, a_id, "Alice's old", "slow", unit(2))
    db_session.add(MemoryConflict(user_id=a_id, existing_memory_id=old.memory_id, new_text="Alice's new", new_type="slow",
                                  new_category="c", source_chat_id=chat_id, source_message_id=message_id,
                                  status="pending", created_at=START))
    db_session.commit()
    empty = {"saved": [], "conflicts": []}
    # Bob asks with Alice's ids
    assert client.get(f"/memories/activity?chat_id={chat_id}&message_id={message_id}", headers=b_headers).json() == empty
    # Bob asks with his own chat but Alice's message id, and the other way round
    b_chat, b_message = chat_with_message(db_session, b_id)
    assert client.get(f"/memories/activity?chat_id={b_chat}&message_id={message_id}", headers=b_headers).json() == empty
    assert client.get(f"/memories/activity?chat_id={chat_id}&message_id={b_message}", headers=a_headers).json() == empty
    # and Alice still sees hers
    assert len(client.get(f"/memories/activity?chat_id={chat_id}&message_id={message_id}", headers=a_headers).json()["saved"]) == 1
