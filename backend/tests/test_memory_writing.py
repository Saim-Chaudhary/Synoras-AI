"""Writing memories after a reply: restating, contradictions, the negation rule, secrets, switches.

The model answers are fake (tests/memory_helpers.py) and the vectors are hand-made, so the
similarity of two statements is exactly what each test says.
"""

import pytest
from sqlalchemy import select

from app.memory import extraction, service, store
from app.memory.store import Source
from app.models.chat import Chat, Message
from app.models.memory import Memory, MemoryConflict, MemoryVersion
from app.models.user import User
from tests.chat_helpers import chat_settings, register_user
from tests.memory_helpers import (  # noqa: F401
    START,
    add_memory,
    candidate,
    embedder,
    fake_clock,
    model,
    near,
    unit,
    user_id_of,
)

pytestmark = pytest.mark.integration

OLD = "The user likes tea"


@pytest.fixture
def settings():
    return chat_settings()


@pytest.fixture
def alice_headers(client):
    return register_user(client, "alice-write@example.com")


@pytest.fixture
def alice(client, alice_headers):
    return user_id_of(client, alice_headers)


def say(db, user_id, text):
    """A chat with one user message; returns what run_extraction needs."""
    chat = Chat(user_id=user_id, title="t")
    db.add(chat)
    db.flush()
    message = Message(chat_id=chat.chat_id, sender="user", text=text)
    db.add(message)
    db.commit()
    return chat.chat_id, message.message_id


def run(db, settings, user_id, text="I like tea"):
    chat_id, message_id = say(db, user_id, text)
    return service.run_extraction(lambda: _Same(db), settings, user_id, chat_id, message_id)


class _Same:
    """A session factory result that does not close the shared test session."""

    def __init__(self, db):
        self.db = db

    def __enter__(self):
        return self.db

    def __exit__(self, *args):
        return False


def memories(db, user_id):
    db.expire_all()
    return list(db.scalars(select(Memory).where(Memory.user_id == user_id).order_by(Memory.memory_id)))


def conflicts(db, user_id):
    db.expire_all()
    return list(db.scalars(select(MemoryConflict).where(MemoryConflict.user_id == user_id)))


def test_a_new_fact_is_saved_with_its_source(db_session, settings, model, embedder, fake_clock, alice):
    model.candidates = [candidate("The user lives in Lahore", "slow", "Identity")]
    chat_id, message_id = say(db_session, alice, "I live in Lahore")
    assert service.run_extraction(lambda: _Same(db_session), settings, alice, chat_id, message_id) == "created"
    [saved] = memories(db_session, alice)
    assert (saved.text, saved.type, saved.category, saved.confidence, saved.status) == ("The user lives in Lahore", "slow", "identity", 1.0, "active")
    assert (saved.source_chat_id, saved.source_message_id) == (chat_id, message_id)
    assert saved.last_confirmed_at == START
    assert [v.reason for v in db_session.scalars(select(MemoryVersion).where(MemoryVersion.memory_id == saved.memory_id))] == ["created"]
    # the extractor saw the user's message
    assert model.candidate_calls[0][-1] == ("user", "I live in Lahore")


def test_nothing_worth_keeping_saves_nothing(db_session, settings, model, embedder, alice):
    model.candidates = []
    assert run(db_session, settings, alice) == "nothing"
    assert memories(db_session, alice) == []


def test_restating_confirms_instead_of_duplicating(db_session, settings, model, embedder, fake_clock, alice):
    old = add_memory(db_session, alice, OLD, "fast", unit(1), confirmed=START)
    fake_clock.advance(10)
    embedder.vectors["The user likes tea a lot"] = near(1, 0.95)  # very similar
    model.candidates = [candidate("The user likes tea a lot", "fast")]
    assert run(db_session, settings, alice) == "confirmed"
    [only] = memories(db_session, alice)
    assert only.memory_id == old.memory_id and only.text == OLD  # no duplicate, no overwrite
    assert only.last_confirmed_at == fake_clock.value  # the clock was reset
    assert model.verdict_calls == []  # no model needed above the restate threshold
    assert conflicts(db_session, alice) == []
    reasons = [v.reason for v in db_session.scalars(select(MemoryVersion).where(MemoryVersion.memory_id == old.memory_id).order_by(MemoryVersion.version_id))]
    assert reasons == ["created", "confirmed"]


def test_restating_a_memory_that_needs_a_check_wakes_it_up(db_session, settings, model, embedder, fake_clock, alice):
    add_memory(db_session, alice, OLD, "fast", unit(1), status="needs_check")
    fake_clock.advance(60)
    embedder.vectors["The user likes tea"] = unit(1)
    model.candidates = [candidate("The user likes tea", "fast")]
    assert run(db_session, settings, alice) == "confirmed"
    assert memories(db_session, alice)[0].status == "active"


def test_a_contradiction_creates_a_conflict_and_changes_nothing(db_session, settings, model, embedder, fake_clock, alice):
    add_memory(db_session, alice, "The user lives in Lahore", "slow", unit(1))
    embedder.vectors["The user lives in Karachi"] = near(1, 0.8)  # between 0.75 and 0.90
    model.candidates = [candidate("The user lives in Karachi", "slow", "identity")]
    model.verdict = "contradicts"
    assert run(db_session, settings, alice, "I moved to Karachi") == "conflict"
    [only] = memories(db_session, alice)
    assert only.text == "The user lives in Lahore" and only.last_confirmed_at == START  # untouched
    [conflict] = conflicts(db_session, alice)
    assert (conflict.status, conflict.resolution, conflict.new_text) == ("pending", None, "The user lives in Karachi")
    assert conflict.existing_memory_id == only.memory_id
    assert model.verdict_calls == [("The user lives in Lahore", "The user lives in Karachi")]


def test_the_judge_saying_same_confirms(db_session, settings, model, embedder, fake_clock, alice):
    add_memory(db_session, alice, "The user lives in Lahore", "slow", unit(1))
    fake_clock.advance(5)
    embedder.vectors["The user is based in Lahore"] = near(1, 0.8)
    model.candidates = [candidate("The user is based in Lahore")]
    model.verdict = "same"
    assert run(db_session, settings, alice) == "confirmed"
    assert memories(db_session, alice)[0].last_confirmed_at == fake_clock.value
    assert conflicts(db_session, alice) == []


def test_the_judge_saying_unrelated_saves_a_new_memory(db_session, settings, model, embedder, alice):
    add_memory(db_session, alice, "The user lives in Lahore", "slow", unit(1))
    embedder.vectors["The user studies law"] = near(1, 0.8)
    model.candidates = [candidate("The user studies law")]
    model.verdict = "unrelated"
    assert run(db_session, settings, alice) == "created"
    assert len(memories(db_session, alice)) == 2 and conflicts(db_session, alice) == []


def test_when_the_judge_cannot_answer_the_user_is_asked(db_session, settings, model, embedder, alice):
    add_memory(db_session, alice, "The user lives in Lahore", "slow", unit(1))
    embedder.vectors["The user lives in Karachi"] = near(1, 0.8)
    model.candidates = [candidate("The user lives in Karachi")]
    model.verdict = None  # the model failed: prefer asking over a silent merge
    assert run(db_session, settings, alice) == "conflict"
    assert len(memories(db_session, alice)) == 1 and len(conflicts(db_session, alice)) == 1


def test_not_similar_enough_is_a_new_memory_without_asking_a_model(db_session, settings, model, embedder, alice):
    add_memory(db_session, alice, "The user lives in Lahore", "slow", unit(1))
    embedder.vectors["The user plays chess"] = near(1, 0.5)
    model.candidates = [candidate("The user plays chess")]
    assert run(db_session, settings, alice) == "created"
    assert model.verdict_calls == []


@pytest.mark.parametrize(
    "stored, new",
    [
        ("The user likes tea", "The user does not like tea"),
        ("The user likes tea", "The user dislikes tea"),
        ("The user works with Python", "The user works without Python"),
    ],
)
def test_negation_is_never_merged_even_when_nearly_identical(db_session, settings, model, embedder, alice, stored, new):
    add_memory(db_session, alice, stored, "slow", unit(1))
    embedder.vectors[new] = near(1, 0.97)  # the embedding says "same": the word rule wins
    model.candidates = [candidate(new)]
    model.verdict = "same"  # even a model that says "same" is not asked
    assert run(db_session, settings, alice) == "conflict"
    assert model.verdict_calls == []
    [only] = memories(db_session, alice)
    assert only.text == stored
    assert conflicts(db_session, alice)[0].new_text == new


def test_the_same_conflict_is_not_queued_twice(db_session, settings, model, embedder, alice):
    add_memory(db_session, alice, OLD, "slow", unit(1))
    embedder.vectors["The user does not like tea"] = near(1, 0.97)
    model.candidates = [candidate("The user does not like tea")]
    run(db_session, settings, alice)
    run(db_session, settings, alice)
    assert len(conflicts(db_session, alice)) == 1


def test_a_message_with_a_secret_is_never_sent_to_the_model(db_session, settings, model, embedder, alice):
    model.candidates = [candidate("The user has a password")]
    assert run(db_session, settings, alice, "my password is hunter2, remember it") == "secret"
    assert model.candidate_calls == [] and memories(db_session, alice) == []


def test_a_secret_in_earlier_messages_is_left_out_of_the_context(db_session, settings, model, embedder, alice):
    chat = Chat(user_id=alice, title="t")
    db_session.add(chat)
    db_session.flush()
    db_session.add_all([
        Message(chat_id=chat.chat_id, sender="user", text="my card is 4111 1111 1111 1111"),
        Message(chat_id=chat.chat_id, sender="assistant", text="Please do not share card numbers."),
    ])
    last = Message(chat_id=chat.chat_id, sender="user", text="I like tea")
    db_session.add(last)
    db_session.commit()
    model.candidates = []
    service.run_extraction(lambda: _Same(db_session), settings, alice, chat.chat_id, last.message_id)
    sent = model.candidate_calls[0]
    assert ("user", "I like tea") == sent[-1]
    assert all("4111" not in text for _, text in sent)
    assert ("assistant", "Please do not share card numbers.") in sent


def test_a_secret_in_what_the_model_returns_is_dropped(db_session, settings, model, embedder, alice):
    model.candidates = [candidate("The user's api key is sk-abcdefghijklmnopqrstuvwx")]
    assert run(db_session, settings, alice) == "skipped:secret"
    assert memories(db_session, alice) == []


def test_memory_off_means_nothing_is_read_or_stored(client, db_session, settings, model, embedder, alice, alice_headers):
    client.patch("/settings/memory", json={"enabled": False}, headers=alice_headers)
    model.candidates = [candidate("The user likes tea")]
    assert run(db_session, settings, alice) == "off"
    assert model.candidate_calls == [] and memories(db_session, alice) == []


def test_no_provider_means_memory_is_not_collected(db_session, settings, model, embedder, alice):
    settings.memory_extraction_provider = ""
    assert run(db_session, settings, alice) == "no_provider"
    assert model.candidate_calls == []


def test_a_failing_model_is_logged_and_ignored(db_session, settings, model, embedder, alice):
    model.candidate_error = RuntimeError("model is down")
    assert run(db_session, settings, alice) == "failed"  # no exception reaches the worker
    assert memories(db_session, alice) == []


def test_an_embedding_failure_is_ignored_too(db_session, settings, model, embedder, alice):
    model.candidates = [candidate("The user likes tea")]
    embedder.error = ConnectionError("ollama is down")
    assert run(db_session, settings, alice) == "failed"


def test_the_cap_stops_new_memories_but_not_confirmations(db_session, settings, model, embedder, fake_clock, alice):
    settings.memory_max_per_user = 1
    add_memory(db_session, alice, OLD, "slow", unit(1))
    embedder.vectors["The user plays chess"] = unit(5)
    model.candidates = [candidate("The user plays chess")]
    assert run(db_session, settings, alice) == "skipped:full"
    assert len(memories(db_session, alice)) == 1
    embedder.vectors["The user likes tea."] = near(1, 0.95)
    model.candidates = [candidate("The user likes tea.")]
    assert run(db_session, settings, alice) == "confirmed"


def test_archived_memories_are_not_compared(db_session, settings, model, embedder, alice):
    add_memory(db_session, alice, OLD, "slow", unit(1), status="archived")
    embedder.vectors["The user does not like tea"] = near(1, 0.97)
    model.candidates = [candidate("The user does not like tea")]
    assert run(db_session, settings, alice) == "created"


def test_only_the_users_own_memories_are_compared(client, db_session, settings, model, embedder, alice):
    other = user_id_of(client, register_user(client, "bob-write@example.com"))
    add_memory(db_session, other, OLD, "slow", unit(1))
    embedder.vectors["The user does not like tea"] = near(1, 0.97)
    model.candidates = [candidate("The user does not like tea")]
    assert run(db_session, settings, alice) == "created"
    assert conflicts(db_session, alice) == [] and len(memories(db_session, other)) == 1


# ---------- stage M2-0: facts in the same category that look less alike (decisions A56) ----------


def test_same_category_helper_ignores_case_spaces_and_a_plural_s():
    assert store.same_category("Preference", "preferences")
    assert store.same_category("  Identity ", "identity")
    assert store.same_category("business", "business")
    assert not store.same_category("preference", "identity")
    assert not store.same_category("plan", "project")


def test_moving_house_is_a_conflict_even_when_the_vectors_are_not_close(db_session, settings, model, embedder, alice):
    add_memory(db_session, alice, "The user lives in Lahore", "slow", unit(1), category="identity")
    embedder.vectors["The user moved to Karachi"] = near(1, 0.6)  # below the 0.75 line
    model.candidates = [candidate("The user moved to Karachi", "slow", "Identity")]
    model.verdict = "contradicts"
    assert run(db_session, settings, alice, "I moved to Karachi") == "conflict"
    assert model.verdict_calls == [("The user lives in Lahore", "The user moved to Karachi")]
    [only] = memories(db_session, alice)
    assert only.text == "The user lives in Lahore"  # nothing was changed or merged
    assert conflicts(db_session, alice)[0].new_text == "The user moved to Karachi"


def test_two_unrelated_facts_in_one_category_do_not_make_a_false_conflict(db_session, settings, model, embedder, alice):
    add_memory(db_session, alice, "The user likes tea", "slow", unit(1), category="preference")
    embedder.vectors["The user studies HCI"] = near(1, 0.6)
    model.candidates = [candidate("The user studies HCI", "slow", "preference")]
    model.verdict = "unrelated"
    assert run(db_session, settings, alice) == "created"
    assert len(model.verdict_calls) == 1
    assert len(memories(db_session, alice)) == 2 and conflicts(db_session, alice) == []


def test_another_category_or_a_lower_similarity_never_asks_the_judge(db_session, settings, model, embedder, alice):
    add_memory(db_session, alice, "The user likes tea", "slow", unit(1), category="preference")
    add_memory(db_session, alice, "The user likes cricket", "slow", unit(3), category="preference")
    embedder.vectors["The user studies HCI"] = near(1, 0.6)
    model.candidates = [candidate("The user studies HCI", "slow", "skill")]  # a different category
    assert run(db_session, settings, alice) == "created"
    embedder.vectors["The user plays chess"] = near(3, 0.5)  # same category, but below 0.55
    model.candidates = [candidate("The user plays chess", "slow", "preference")]
    assert run(db_session, settings, alice) == "created"
    assert model.verdict_calls == []


def test_the_category_match_ignores_case_and_a_plural_s(db_session, settings, model, embedder, alice):
    add_memory(db_session, alice, "The user lives in Lahore", "slow", unit(1), category="preference")
    embedder.vectors["The user moved to Karachi"] = near(1, 0.6)
    model.candidates = [candidate("The user moved to Karachi", "slow", " Preferences ")]
    assert run(db_session, settings, alice) == "conflict"


def test_a_judge_that_cannot_answer_in_the_lower_band_asks_the_user(db_session, settings, model, embedder, alice):
    add_memory(db_session, alice, "The user lives in Lahore", "slow", unit(1), category="identity")
    embedder.vectors["The user moved to Karachi"] = near(1, 0.6)
    model.candidates = [candidate("The user moved to Karachi", "slow", "identity")]
    model.verdict = None
    assert run(db_session, settings, alice) == "conflict"


def test_the_judge_saying_same_in_the_lower_band_confirms(db_session, settings, model, embedder, fake_clock, alice):
    add_memory(db_session, alice, "The user lives in Lahore", "slow", unit(1), category="identity")
    fake_clock.advance(3)
    embedder.vectors["The user is from Lahore"] = near(1, 0.6)
    model.candidates = [candidate("The user is from Lahore", "slow", "identity")]
    model.verdict = "same"
    assert run(db_session, settings, alice) == "confirmed"
    assert len(memories(db_session, alice)) == 1 and conflicts(db_session, alice) == []


def test_the_word_rule_is_only_a_shortcut_in_the_upper_band(db_session, settings, model, embedder, alice):
    # "likes tea" / "does not like coffee" are not alike enough (0.6) for the word rule: the judge decides
    add_memory(db_session, alice, "The user likes tea", "slow", unit(1), category="preference")
    embedder.vectors["The user does not like coffee"] = near(1, 0.6)
    model.candidates = [candidate("The user does not like coffee", "slow", "preference")]
    model.verdict = "unrelated"
    assert run(db_session, settings, alice) == "created"
    assert len(model.verdict_calls) == 1
    # but above 0.75 the word rule still comes first and no model is asked
    embedder.vectors["The user does not like tea"] = near(1, 0.9)
    model.candidates = [candidate("The user does not like tea", "slow", "preference")]
    assert run(db_session, settings, alice) == "conflict"
    assert len(model.verdict_calls) == 1


def test_one_message_asks_the_judge_at_most_three_times(db_session, settings, model, embedder, alice, caplog):
    for index in range(1, 5):
        add_memory(db_session, alice, f"stored {index}", "slow", unit(index), category="preference")
        embedder.vectors[f"new {index}"] = near(index, 0.6)
    model.candidates = [candidate(f"new {index}", "slow", "preference") for index in range(1, 5)]
    model.verdict = "unrelated"
    with caplog.at_level("INFO", logger="app.memory.store"):
        outcome = run(db_session, settings, alice)
    assert len(model.verdict_calls) == 3  # the fourth fact was not judged
    assert outcome == "created,created,created,created"  # lower band without a judge: a new memory
    assert len(memories(db_session, alice)) == 8
    assert any("judge limit" in record.message for record in caplog.records)


def test_when_the_judge_limit_is_used_up_the_upper_band_is_still_a_conflict(db_session, settings, model, embedder, alice):
    settings.memory_max_judge_calls_per_message = 0
    add_memory(db_session, alice, "The user lives in Lahore", "slow", unit(1), category="identity")
    embedder.vectors["The user lives in Karachi"] = near(1, 0.8)
    model.candidates = [candidate("The user lives in Karachi", "slow", "identity")]
    assert run(db_session, settings, alice) == "conflict"
    assert model.verdict_calls == []


def test_the_judge_limit_is_counted_per_message_not_per_user(db_session, settings, model, embedder, alice):
    settings.memory_max_judge_calls_per_message = 1
    add_memory(db_session, alice, "stored 1", "slow", unit(1), category="preference")
    add_memory(db_session, alice, "stored 2", "slow", unit(2), category="preference")
    embedder.vectors["new 1"] = near(1, 0.6)
    model.candidates = [candidate("new 1", "slow", "preference")]
    model.verdict = "unrelated"
    run(db_session, settings, alice)
    embedder.vectors["new 2"] = near(2, 0.6)
    model.candidates = [candidate("new 2", "slow", "preference")]
    run(db_session, settings, alice)  # another message: a fresh budget
    assert len(model.verdict_calls) == 2
