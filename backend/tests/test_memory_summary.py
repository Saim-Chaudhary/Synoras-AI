"""The summary paragraph: written from active memories only, refreshed in the background, and never
showing something that was deleted. The model is fake; no Redis (asking for a job only records it)."""

from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from app.memory import profile
from app.models.memory import MemorySummaryText
from app.rag import extraction_llm
from app.routing.types import ModelCallError, Tier
from tests.chat_helpers import register_user
from tests.memory_helpers import add_memory, embedder, fake_clock, unit, user_id_of  # noqa: F401

pytestmark = pytest.mark.integration

SECOND = 1 / 86400  # the fake clock counts in days
GOOD = "Hassan studies software engineering and likes Python."


class FakeWriter:
    """Stands in for the model that writes the paragraph. `answers` are used in order; the last repeats."""

    def __init__(self):
        self.answers: list[str | Exception] = [GOOD]
        self.calls: list[str] = []
        self.during = None  # called while "writing", to change memories at that moment

    def __call__(self, schema, system, user, tier, settings):
        assert schema is profile.Paragraph
        self.calls.append(user)
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if self.during:
            self.during()
        if isinstance(answer, Exception):
            raise answer
        return SimpleNamespace(value=profile.Paragraph(paragraph=answer))


@pytest.fixture
def writer(monkeypatch):
    fake = FakeWriter()
    monkeypatch.setattr(extraction_llm, "ask_structured", fake)
    return fake


@pytest.fixture
def alice(client):
    headers = register_user(client, "alice-summary@example.com")
    return SimpleNamespace(headers=headers, id=user_id_of(client, headers))


def two_memories(db, user_id):
    first = add_memory(db, user_id, "The user is named Hassan", vector=unit(1), category="identity")
    second = add_memory(db, user_id, "The user studies software engineering and likes Python", vector=unit(2), category="skill")
    return first, second


def write(db, settings, user_id, force=False):
    return profile.run(lambda: nullcontext(db), settings, user_id, force)


def shown(client, alice):
    return client.get("/memories/summary-text", headers=alice.headers).json()


def written(db_session, client, test_settings, alice):
    """Two memories and a first summary."""
    memories = two_memories(db_session, alice.id)
    assert write(db_session, test_settings, alice.id) == "written"
    return memories


def test_fewer_than_two_memories_have_no_summary(client, alice, writer, db_session, fake_clock, queued_summaries):
    assert shown(client, alice)["state"] == "too_few"
    add_memory(db_session, alice.id, "The user is named Hassan", vector=unit(1))
    assert shown(client, alice)["state"] == "too_few"
    assert queued_summaries == [] and writer.calls == []


def test_the_first_summary_is_asked_for_and_written(client, alice, writer, db_session, test_settings, fake_clock, queued_summaries):
    two_memories(db_session, alice.id)
    first = shown(client, alice)
    assert (first["state"], first["text"]) == ("updating", None)
    assert [job[0] for job in queued_summaries] == [alice.id]
    assert write(db_session, test_settings, alice.id) == "written"
    ready = shown(client, alice)
    assert (ready["state"], ready["text"], ready["memory_count"], ready["newer"]) == ("ready", GOOD, 2, False)
    assert "- [identity] The user is named Hassan" in writer.calls[0]


def test_only_active_memories_are_used(client, alice, writer, db_session, test_settings, fake_clock):
    two_memories(db_session, alice.id)
    add_memory(db_session, alice.id, "The user used to like Java", vector=unit(3), status="archived")
    add_memory(db_session, alice.id, "The user is preparing for a quiz", vector=unit(4), status="needs_check")
    write(db_session, test_settings, alice.id)
    assert "Java" not in writer.calls[0] and "quiz" not in writer.calls[0]


def test_nothing_changed_means_nothing_is_written_again(client, alice, writer, db_session, test_settings, fake_clock, queued_summaries):
    written(db_session, client, test_settings, alice)
    queued_summaries.clear()
    fake_clock.advance(3600 * SECOND)
    assert client.post("/memories/summary-text/refresh", headers=alice.headers).json()["text"] == GOOD
    assert write(db_session, test_settings, alice.id, force=True) == "unchanged"
    assert queued_summaries == [] and len(writer.calls) == 1


def test_new_memories_wait_for_the_interval_and_the_old_text_stays(
    client, alice, writer, db_session, test_settings, fake_clock, queued_summaries
):
    written(db_session, client, test_settings, alice)
    add_memory(db_session, alice.id, "The user likes chess", vector=unit(3))
    fake_clock.advance(30 * SECOND)
    queued_summaries.clear()
    assert write(db_session, test_settings, alice.id) == "later"
    user_id, force, countdown = queued_summaries[-1]
    assert (user_id, force) == (alice.id, False) and 0 < countdown <= test_settings.memory_summary_min_seconds
    body = shown(client, alice)
    assert (body["state"], body["text"], body["newer"]) == ("ready", GOOD, True)
    fake_clock.advance(test_settings.memory_summary_min_seconds * SECOND)
    assert write(db_session, test_settings, alice.id) == "written"
    assert shown(client, alice)["memory_count"] == 3


def test_the_refresh_button_does_not_wait(client, alice, writer, db_session, test_settings, fake_clock, queued_summaries):
    written(db_session, client, test_settings, alice)
    add_memory(db_session, alice.id, "The user likes chess", vector=unit(3))
    queued_summaries.clear()
    client.post("/memories/summary-text/refresh", headers=alice.headers)
    assert queued_summaries[0][:2] == (alice.id, True)
    assert write(db_session, test_settings, alice.id, force=True) == "written"


@pytest.mark.parametrize("change", ["delete", "archive", "edit", "bulk"])
def test_a_removed_or_changed_memory_is_never_shown_again(
    change, client, alice, writer, db_session, test_settings, fake_clock, queued_summaries, embedder
):
    name, skill = written(db_session, client, test_settings, alice)
    add_memory(db_session, alice.id, "The user likes chess", vector=unit(3))
    add_memory(db_session, alice.id, "The user likes tea", vector=unit(4))
    queued_summaries.clear()
    path = f"/memories/{skill.memory_id}"
    if change == "delete":
        client.delete(path, headers=alice.headers)
    elif change == "archive":
        client.patch(path, json={"status": "archived"}, headers=alice.headers)
    elif change == "edit":
        client.patch(path, json={"text": "The user likes Go"}, headers=alice.headers)
    else:
        client.post("/memories/bulk", json={"ids": [skill.memory_id], "action": "delete"}, headers=alice.headers)
    # gone from the database at once, not only hidden
    db_session.expire_all()
    assert db_session.get(MemorySummaryText, alice.id).text == ""
    assert queued_summaries and queued_summaries[0][2] == profile.DEBOUNCE_SECONDS
    body = shown(client, alice)
    assert (body["state"], body["text"]) == ("updating", None)
    writer.answers = [GOOD, "Hassan likes chess and tea."]  # the first still says "Python", which is gone
    writer.answers.pop(0)
    assert write(db_session, test_settings, alice.id) == "written"  # no waiting for the interval
    assert shown(client, alice)["text"] == "Hassan likes chess and tea."


def test_delete_all_removes_the_summary(client, alice, writer, db_session, test_settings, fake_clock):
    written(db_session, client, test_settings, alice)
    client.request("DELETE", "/memories", json={"confirm": True}, headers=alice.headers)
    db_session.expire_all()
    assert db_session.get(MemorySummaryText, alice.id) is None
    assert shown(client, alice)["state"] == "too_few"


def test_memory_off_hides_the_summary_and_writes_nothing(client, alice, writer, db_session, test_settings, fake_clock, queued_summaries):
    written(db_session, client, test_settings, alice)
    client.patch("/settings/memory", json={"enabled": False}, headers=alice.headers)
    add_memory(db_session, alice.id, "The user likes chess", vector=unit(3))
    queued_summaries.clear()
    body = shown(client, alice)
    assert (body["state"], body["text"]) == ("off", None)
    client.post("/memories/summary-text/refresh", headers=alice.headers)
    assert queued_summaries == []
    assert write(db_session, test_settings, alice.id, force=True) == "off"
    assert len(writer.calls) == 1


def test_an_invented_name_is_tried_once_more(client, alice, writer, db_session, test_settings, fake_clock):
    two_memories(db_session, alice.id)
    writer.answers = ["Hassan studies software engineering at Oxford.", GOOD]
    assert write(db_session, test_settings, alice.id) == "written"
    assert len(writer.calls) == 2 and shown(client, alice)["text"] == GOOD


def test_a_paragraph_that_is_too_long_is_asked_for_again(client, alice, writer, db_session, test_settings, fake_clock):
    two_memories(db_session, alice.id)
    writer.answers = ["Hassan likes Python. " * 60, GOOD]
    assert write(db_session, test_settings, alice.id) == "written"
    assert len(writer.calls) == 2 and shown(client, alice)["text"] == GOOD


@pytest.mark.parametrize("bad", ["Hassan is 23 years old.", ModelCallError("rate_limited", "Free limit reached", Tier.SMALL_CLOUD)])
def test_a_bad_answer_keeps_the_old_summary(bad, client, alice, writer, db_session, test_settings, fake_clock, queued_summaries):
    written(db_session, client, test_settings, alice)
    add_memory(db_session, alice.id, "The user likes chess", vector=unit(3))
    writer.answers = [bad]
    fake_clock.advance(3600 * SECOND)
    assert write(db_session, test_settings, alice.id) == "failed"
    queued_summaries.clear()
    body = shown(client, alice)
    assert (body["state"], body["text"]) == ("ready", GOOD)
    assert queued_summaries == []  # opening the page does not ask again at once


def test_a_memory_deleted_while_writing_throws_the_text_away(
    client, alice, writer, db_session, test_settings, fake_clock, queued_summaries
):
    first, second = two_memories(db_session, alice.id)
    add_memory(db_session, alice.id, "The user likes chess", vector=unit(3))
    writer.during = lambda: client.delete(f"/memories/{second.memory_id}", headers=alice.headers)
    assert write(db_session, test_settings, alice.id) == "changed"
    db_session.expire_all()
    assert db_session.get(MemorySummaryText, alice.id).text == ""


def test_no_provider_skips_quietly(client, alice, writer, db_session, test_settings, fake_clock, queued_summaries):
    two_memories(db_session, alice.id)
    test_settings.memory_extraction_provider = ""
    assert shown(client, alice)["state"] == "unavailable"
    assert write(db_session, test_settings, alice.id) == "no_provider"
    assert queued_summaries == [] and writer.calls == []


def test_nobody_else_gets_my_summary(client, alice, writer, db_session, test_settings, fake_clock):
    written(db_session, client, test_settings, alice)
    other = register_user(client, "bob-summary@example.com")
    assert client.get("/memories/summary-text", headers=other).json()["text"] is None
    assert client.get("/memories/summary-text").status_code == 401


@pytest.mark.parametrize(
    "paragraph, allowed",
    [
        ("Hassan studies software engineering and likes Python.", True),
        ("The user is Hassan. They study software engineering. Currently they like Python.", True),
        ("Hassan studies software engineering at MIT.", False),
        ("Hassan has 3 years of experience.", False),
        ("Ali likes Python.", False),
        ("Sam studies software engineering.", False),  # "Sam" is not the stop word "same"
    ],
)
def test_every_name_and_number_must_come_from_the_facts(paragraph, allowed):
    facts = ["The user is named Hassan", "The user studies software engineering and likes Python"]
    assert profile.only_from_facts(paragraph, facts) is allowed


def test_a_name_that_looks_like_a_filler_word_is_checked_properly():
    facts = ["The user is named Sam.", "The user's FYP is called Orbit."]
    assert profile.only_from_facts("Sam's final year project is called Orbit.", facts)
    assert not profile.only_from_facts("The user is called Sam.", ["The user's FYP is called Orbit."])
