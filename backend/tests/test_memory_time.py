"""Memory and time: the sweep, the daily job, "needs a check", and the re-check prompts.

The clock is fake (tests/memory_helpers.py), so "30 days later" takes no time.
"""

from datetime import timedelta

import pytest
from sqlalchemy import event, select

from app.memory import store
from app.models.chat import Chat
from app.models.memory import Memory, MemoryRecheck
from tests.chat_helpers import chat_settings, register_user
from tests.memory_helpers import START, add_memory, embedder, fake_clock, near, unit, user_id_of  # noqa: F401

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
def _env(embedder, fake_clock):
    pass


@pytest.fixture
def settings():
    return chat_settings()


@pytest.fixture
def alice(client):
    headers = register_user(client, "alice-time@example.com")
    return headers, user_id_of(client, headers)


def status_of(db, memory):
    db.expire_all()
    return db.get(Memory, memory.memory_id).status


def test_the_threshold_is_crossed_at_the_half_life_of_each_type(db_session, settings, alice):
    _, uid = alice
    fast = add_memory(db_session, uid, "fast fact", "fast", unit(1))
    slow = add_memory(db_session, uid, "slow fact", "slow", unit(2))
    stable = add_memory(db_session, uid, "stable fact", "stable", unit(3))

    store.sweep(db_session, settings, START + timedelta(days=22), uid)
    assert [status_of(db_session, m) for m in (fast, slow, stable)] == ["active"] * 3
    store.sweep(db_session, settings, START + timedelta(days=24), uid)
    assert [status_of(db_session, m) for m in (fast, slow, stable)] == ["needs_check", "active", "active"]
    store.sweep(db_session, settings, START + timedelta(days=140), uid)
    assert [status_of(db_session, m) for m in (fast, slow, stable)] == ["needs_check", "needs_check", "active"]
    store.sweep(db_session, settings, START + timedelta(days=700), uid)
    assert status_of(db_session, stable) == "needs_check"


def test_the_sweep_is_one_update_statement(db_session, settings, alice):
    _, uid = alice
    for index in range(20):
        add_memory(db_session, uid, f"fact {index}", "fast", unit(index + 1))
    statements = []

    def record(connection, cursor, statement, *rest):
        statements.append(statement)

    engine = db_session.get_bind()
    event.listen(engine, "before_cursor_execute", record)
    try:
        store.sweep(db_session, settings, START + timedelta(days=60), uid)
    finally:
        event.remove(engine, "before_cursor_execute", record)
    updates = [s for s in statements if s.lstrip().upper().startswith("UPDATE")]
    assert len(updates) == 1
    db_session.expire_all()
    assert db_session.scalar(select(Memory.status).where(Memory.user_id == uid).limit(1)) == "needs_check"


def test_the_app_is_right_even_if_the_daily_job_never_ran(client, alice, db_session, fake_clock):
    headers, uid = alice
    add_memory(db_session, uid, "The user has an exam", "fast", unit(1))
    fake_clock.advance(40)  # no job, no sweep: just a read
    [item] = client.get("/memories", headers=headers).json()
    assert item["status"] == "needs_check" and item["confidence"] < 0.5 and item["days_until_check"] == 0.0


def test_the_daily_job_refreshes_confidence_marks_and_is_safe_to_repeat(db_session, settings, alice):
    _, uid = alice
    fast = add_memory(db_session, uid, "fast fact", "fast", unit(1))
    slow = add_memory(db_session, uid, "slow fact", "slow", unit(2))
    archived = add_memory(db_session, uid, "old fact", "fast", unit(3), status="archived")
    later = START + timedelta(days=30)
    refreshed, marked = store.daily_sweep(db_session, settings, later)
    assert marked == 1
    db_session.expire_all()
    assert db_session.get(Memory, fast.memory_id).status == "needs_check"
    assert db_session.get(Memory, fast.memory_id).confidence == pytest.approx(0.4066, abs=0.001)  # exp(-0.9)
    assert db_session.get(Memory, slow.memory_id).confidence == pytest.approx(0.8607, abs=0.001)  # exp(-0.15)
    assert db_session.get(Memory, archived.memory_id).confidence == 1.0  # archived memories are left alone
    assert db_session.get(Memory, archived.memory_id).status == "archived"
    # running it twice never decays twice
    again = store.daily_sweep(db_session, settings, later)
    assert again[1] == 0
    db_session.expire_all()
    assert db_session.get(Memory, fast.memory_id).confidence == pytest.approx(0.4066, abs=0.001)


def test_the_sweep_only_touches_the_users_own_memories(client, db_session, settings, alice):
    _, uid = alice
    other = user_id_of(client, register_user(client, "bob-time@example.com"))
    mine = add_memory(db_session, uid, "mine", "fast", unit(1))
    theirs = add_memory(db_session, other, "theirs", "fast", unit(2))
    store.sweep(db_session, settings, START + timedelta(days=60), uid)
    assert status_of(db_session, mine) == "needs_check" and status_of(db_session, theirs) == "active"


def test_confirm_edit_and_resolve_each_reset_the_clock(client, alice, db_session, fake_clock):
    headers, uid = alice
    fake_clock.advance(0)
    ids = [client.post("/memories", json={"text": f"fact {n}", "type": "fast"}, headers=headers).json()["memory_id"] for n in range(2)]
    fake_clock.advance(30)
    client.get("/memories", headers=headers)  # both need a check now
    client.post(f"/memories/{ids[0]}/confirm", headers=headers)
    client.patch(f"/memories/{ids[1]}", json={"text": "fact 1 changed"}, headers=headers)
    for item in client.get("/memories", headers=headers).json():
        assert item["status"] == "active" and item["confidence"] == 1.0


def test_using_a_memory_in_an_answer_does_not_reinforce_it(db_session, settings, alice, fake_clock, embedder):
    _, uid = alice
    memory = add_memory(db_session, uid, "The user likes tea", "slow", unit(1))
    embedder.vectors["tea?"] = unit(1)  # relevant to the memory
    fake_clock.advance(50)
    for _ in range(3):
        found = store.recall(db_session, uid, "tea?", settings, fake_clock.value)
        assert [m.memory_id for m in found] == [memory.memory_id]
    db_session.expire_all()
    assert db_session.get(Memory, memory.memory_id).last_confirmed_at == START  # still the old date


# ---------- the "is this still true?" prompts ----------


@pytest.fixture
def stale(db_session, alice, fake_clock):
    """Four stale memories of mixed types and ages, and a chat."""
    headers, uid = alice
    made = {
        "fast_old": add_memory(db_session, uid, "fast old", "fast", unit(1), confirmed=START - timedelta(days=200)),
        "fast_new": add_memory(db_session, uid, "fast new", "fast", unit(2), confirmed=START - timedelta(days=30)),
        "slow": add_memory(db_session, uid, "slow", "slow", unit(3), confirmed=START - timedelta(days=300)),
        "stable": add_memory(db_session, uid, "stable", "stable", unit(4), confirmed=START - timedelta(days=900)),
        "fresh": add_memory(db_session, uid, "fresh", "fast", unit(5), confirmed=START),
    }
    chat = Chat(user_id=uid, title="t")
    db_session.add(chat)
    db_session.commit()
    return made, chat.chat_id


def test_recheck_asks_at_most_two_most_important_first(client, alice, stale):
    headers, _ = alice
    _, chat_id = stale
    items = client.get(f"/memories/recheck?chat_id={chat_id}", headers=headers).json()
    # stable before slow before fast; the "fresh" one is not stale and is never asked
    assert [m["text"] for m in items] == ["stable", "slow"]
    assert all(m["status"] == "needs_check" for m in items)


def test_within_one_type_the_lowest_confidence_comes_first(client, alice, stale, settings, test_settings):
    headers, _ = alice
    made, chat_id = stale
    test_settings.memory_recheck_per_chat = 5
    items = client.get(f"/memories/recheck?chat_id={chat_id}", headers=headers).json()
    assert [m["text"] for m in items] == ["stable", "slow", "fast old", "fast new"]


def test_the_cap_holds_for_the_chat_and_a_reload_gives_the_same_ones(client, alice, stale):
    headers, _ = alice
    _, chat_id = stale
    first = client.get(f"/memories/recheck?chat_id={chat_id}", headers=headers).json()
    again = client.get(f"/memories/recheck?chat_id={chat_id}", headers=headers).json()
    assert [m["memory_id"] for m in again] == [m["memory_id"] for m in first]
    # the user answers one: the cap is still used up, so no third memory is asked
    client.post(f"/memories/{first[0]['memory_id']}/confirm", headers=headers)
    after = client.get(f"/memories/recheck?chat_id={chat_id}", headers=headers).json()
    assert [m["memory_id"] for m in after] == [first[1]["memory_id"]]


def test_a_new_chat_gets_its_own_two(client, alice, stale, db_session):
    headers, uid = alice
    _, chat_id = stale
    client.get(f"/memories/recheck?chat_id={chat_id}", headers=headers)
    other = Chat(user_id=uid, title="second")
    db_session.add(other)
    db_session.commit()
    items = client.get(f"/memories/recheck?chat_id={other.chat_id}", headers=headers).json()
    assert [m["text"] for m in items] == ["stable", "slow"]  # nobody confirmed them, so asked again here


def test_archived_memories_are_never_rechecked(client, alice, db_session, fake_clock):
    headers, uid = alice
    add_memory(db_session, uid, "archived", "stable", unit(1), confirmed=START - timedelta(days=2000), status="archived")
    chat = Chat(user_id=uid, title="t")
    db_session.add(chat)
    db_session.commit()
    assert client.get(f"/memories/recheck?chat_id={chat.chat_id}", headers=headers).json() == []


def test_recheck_of_someone_elses_chat_is_not_found(client, alice, db_session):
    headers, uid = alice
    other = user_id_of(client, register_user(client, "bob-recheck@example.com"))
    chat = Chat(user_id=other, title="bob's")
    db_session.add(chat)
    db_session.commit()
    assert client.get(f"/memories/recheck?chat_id={chat.chat_id}", headers=headers).status_code == 404
    assert client.get("/memories/recheck?chat_id=999999", headers=headers).status_code == 404


def test_recheck_only_returns_my_memories(client, alice, stale, db_session):
    headers, _ = alice
    bob_headers = register_user(client, "bob-recheck2@example.com")
    bob_id = user_id_of(client, bob_headers)
    add_memory(db_session, bob_id, "bob stable", "stable", unit(9), confirmed=START - timedelta(days=2000))
    chat = Chat(user_id=bob_id, title="bob's")
    db_session.add(chat)
    db_session.commit()
    items = client.get(f"/memories/recheck?chat_id={chat.chat_id}", headers=bob_headers).json()
    assert [m["text"] for m in items] == ["bob stable"]
    assert db_session.scalar(select(MemoryRecheck).where(MemoryRecheck.chat_id == chat.chat_id)).memory_id == items[0]["memory_id"]
