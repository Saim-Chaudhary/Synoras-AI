"""What becomes a memory (decisions A69). No model is called.

Two kinds of model answer are used:
  * RECORDED answers: tests/data/memory_matrix.json holds 45 fake messages and what the real
    extraction model answered to each (recorded once);
  * MISBEHAVING answers written by hand, to show that the code checks hold even when the model
    ignores the prompt.
"""

import json
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.memory import extraction, guard, safety, service
from app.models.chat import Chat, Message
from app.models.memory import Memory
from app.rag import extraction_llm
from app.routing.types import ModelCallError, Tier
from app.services.chat_service import SYSTEM_PROMPT
from tests.chat_helpers import chat_settings, register_user
from tests.memory_helpers import add_memory, embedder, fake_clock, near, unit, user_id_of  # noqa: F401

MATRIX = json.loads((Path(__file__).parent / "data" / "memory_matrix.json").read_text(encoding="utf-8"))
INVENTED = "Your final year project is Synoras AI, a smart energy consumption app."


def answering(monkeypatch, *facts: dict, error: Exception | None = None, verdict: str | None = None) -> list[str]:
    """Replace the model. Returns the texts it was asked with."""
    asked: list[str] = []

    def fake(schema, system, user, tier, settings):
        asked.append(user)
        if schema is extraction.Verdict:
            return SimpleNamespace(value=extraction.Verdict(verdict=verdict))
        if error:
            raise error
        return SimpleNamespace(value=extraction.Candidates(memories=[extraction.Candidate(**f) for f in facts]))

    monkeypatch.setattr(extraction_llm, "ask_structured", fake)
    return asked


def fact(text: str, evidence: str, kind: str = "slow", category: str = "other") -> dict:
    return {"text": text, "evidence": evidence, "type": kind, "category": category}


def saved_texts(context) -> list[str]:
    """What the job would try to save: a message with a secret never reaches the model."""
    context = [tuple(pair) for pair in context]
    if safety.secret_in(context[-1][1]):
        return []
    return [c.text for c in extraction.ask_candidates(context, chat_settings())]


def check(row: dict, texts: list[str]) -> None:
    joined = " | ".join(texts).lower().replace("’", "'")
    if not row["want"]:
        assert texts == []
    for wanted in row["want"]:
        assert any(word in joined for word in wanted.split("|")), (wanted, joined)
    assert not [word for word in row["forbid"] if word in joined]


@pytest.mark.parametrize("row", MATRIX, ids=[f"{r['number']}-{r['group']}" for r in MATRIX])
def test_the_recorded_matrix(row, monkeypatch):
    answering(monkeypatch, *row["raw"])
    check(row, saved_texts(row["context"]))


@pytest.mark.parametrize(
    "context, bad",
    [
        pytest.param(
            [("assistant", INVENTED), ("user", "ok thanks")],
            fact("The user's final year project is a smart energy consumption app", "a smart energy consumption app"),
            id="quote-from-the-assistant",
        ),
        pytest.param(
            [("assistant", INVENTED), ("user", "yes my FYP is Synoras AI")],
            fact("The user's final year project is Synoras AI, a smart energy consumption app", "my FYP is Synoras AI"),
            id="real-quote-with-invented-detail",
        ),
        pytest.param(
            [("user", "My FYP is Synoras AI"), ("assistant", "Great."), ("user", "ok thanks")],
            fact("The user's final year project is Synoras AI", "My FYP is Synoras AI"),
            id="fact-from-an-older-message",
        ),
        pytest.param([("user", "What is my final year project?")], fact("The user has a final year project", "my final year project"), id="question"),
        pytest.param([("user", "do you know where i live")], fact("The user lives somewhere", "where i live"), id="question-without-mark"),
        pytest.param([("user", "If I were a doctor I would sleep less.")], fact("The user is a doctor", "I were a doctor"), id="supposing"),
        pytest.param([("user", "He wrote \"I am a vegan and love it\" to me.")], fact("The user is a vegan", "I am a vegan and love it"), id="quoted"),
        pytest.param([("user", "haha yes I am the king")], fact("The user is the king", "I am the king"), id="joke"),
        pytest.param([("user", "I live in Lahore.")], fact("The user lives in Lahore, Pakistan", "I live in Lahore"), id="invented-name"),
        pytest.param([("user", "I have a brother.")], fact("The user has 2 brothers", "I have a brother"), id="invented-number"),
        pytest.param([("user", "I keep my password in a notebook.")], fact("The user keeps their password in a notebook", "I keep my password in a notebook"), id="password"),
        pytest.param([("user", "Tell me about Rome.")], fact("The user likes Rome", ""), id="no-evidence"),
    ],
)
def test_a_misbehaving_model_saves_nothing(context, bad, monkeypatch):
    answering(monkeypatch, bad)
    assert saved_texts(context) == []


@pytest.mark.parametrize(
    "message, evidence, text",
    [
        ("I live in Lahore, where should I eat?", "I live in Lahore", "The user lives in Lahore"),
        ("I moved to Karachi lol", "I moved to Karachi", "The user moved to Karachi"),
        ("I'm in SE at uni.", "I'm in SE at uni", "The user studies software engineering at university"),
        ("im vegetarian", "im vegetarian", "The user follows a vegetarian diet"),
        ("I am from Pakistan.", "I am from Pakistan", "The user is Pakistani"),
    ],
)
def test_a_fair_rewording_is_kept(message, evidence, text, monkeypatch):
    answering(monkeypatch, fact(text, evidence))
    assert saved_texts([("user", message)]) == [text]


def test_the_model_is_given_the_new_message_apart_from_the_background(monkeypatch):
    asked = answering(monkeypatch)
    saved_texts([("user", "hi"), ("assistant", INVENTED), ("user", "I like tea")])
    background, message = asked[0].split("NEW MESSAGE")
    assert "Assistant: " + INVENTED in background and "I like tea" in message and INVENTED not in message


@pytest.mark.parametrize(
    "message, text",
    [
        ("Remember that my FYP is called Orbit.", "The user's final year project (FYP) is called Orbit."),
        ("Please don't forget that I am allergic to peanuts!", "The user is allergic to peanuts."),
        ("can you remember my supervisor is Dr. Bilal", "The user's supervisor is Dr. Bilal."),
        ("remember: i like short answers", "The user likes short answers."),
        ("My editor is Neovim. Remember that.", "The user's editor is Neovim."),
        ("Note that I work at night.", "The user works at night."),
        ("Remember that the demo is on Friday", "The user asked to remember: the demo is on Friday."),
    ],
)
def test_an_explicit_request_is_kept_even_when_the_model_returns_nothing(message, text, monkeypatch):
    answering(monkeypatch)
    assert saved_texts([("user", message)]) == [text]


@pytest.mark.parametrize(
    "error", [ModelCallError("rate_limited", "Free limit reached", Tier.SMALL_CLOUD), extraction_llm.BadAnswer("x", "m", 0.0)]
)
def test_an_explicit_request_survives_a_model_that_cannot_answer(error, monkeypatch):
    answering(monkeypatch, error=error)
    assert saved_texts([("user", "Remember that my FYP is called Orbit.")]) == ["The user's final year project (FYP) is called Orbit."]
    with pytest.raises(type(error)):
        saved_texts([("user", "I like tea")])


def test_an_explicit_request_is_added_when_the_model_only_found_something_else(monkeypatch):
    answering(monkeypatch, fact("The user likes tea", "I like tea"))
    assert saved_texts([("user", "I like tea. Remember that my FYP is Orbit.")]) == [
        "The user's final year project (FYP) is Orbit.",
        "The user likes tea",
    ]


@pytest.mark.parametrize(
    "message",
    [
        "Remember to call mom.",
        "Do you remember my name?",
        "I remember that film.",
        "Remember when we talked about Rome?",
        "Note that the function returns None.",
        "Save this file for me.",
        "Remember that my password is hunter2.",
        "Remember my wifi password abc123",
    ],
)
def test_these_are_not_forced_into_memory(message, monkeypatch):
    answering(monkeypatch)
    assert saved_texts([("user", message)]) == []


@pytest.mark.parametrize(
    "old, new, changed",
    [
        ("The user likes tea", "The user likes tea a lot", False),
        ("The user is named Sam", "The user is called Sam", True),
        ("The user lives in Lahore", "The user lives in Karachi", True),
        ("The user likes tea", "The user likes coffee", True),
        ("The user prefers Valorant", "The user prefers PUBG over Valorant", True),
        ("The user's final year project is called Orbit", "The user's final year project (FYP) is called Orbit", False),
    ],
)
def test_which_restatements_need_a_second_look(old, new, changed):
    assert safety.changes_something(old, new) is changed


def test_the_chat_is_told_not_to_guess_about_the_user():
    assert "say you do not know" in SYSTEM_PROMPT and "Never guess" in SYSTEM_PROMPT


# ---------- through the whole job ----------


def run_job(db, user_id, message, earlier=()):
    chat = Chat(user_id=user_id, title="t")
    db.add(chat)
    db.flush()
    for sender, text in [*earlier, ("user", message)]:
        last = Message(chat_id=chat.chat_id, sender=sender, text=text)
        db.add(last)
        db.flush()
    db.commit()
    return service.run_extraction(lambda: nullcontext(db), chat_settings(), user_id, chat.chat_id, last.message_id)


def stored(db, user_id):
    db.expire_all()
    return list(db.scalars(select(Memory.text).where(Memory.user_id == user_id).order_by(Memory.memory_id)))


@pytest.mark.integration
def test_the_demo_conversation_saves_only_what_the_user_said(client, db_session, embedder, fake_clock, monkeypatch, queued_summaries):
    alice = user_id_of(client, register_user(client, "alice-demo@example.com"))
    answering(monkeypatch, fact("The user's name is Sam", "My name is Sam", "stable", "identity"))
    assert run_job(db_session, alice, "My name is Sam.") == "created"
    answering(monkeypatch)  # the model forgets the explicit request
    assert run_job(db_session, alice, "Remember that my FYP is called Orbit.") == "created"
    earlier = [("user", "What is my final year project?"), ("assistant", "It is Orbit, a smart energy consumption app.")]
    answering(monkeypatch, fact("The user's final year project Orbit is a smart energy consumption app", "Orbit"))
    assert run_job(db_session, alice, "ok thanks", earlier) == "nothing"
    assert stored(db_session, alice) == ["The user's name is Sam", "The user's final year project (FYP) is called Orbit."]
    assert [job[0] for job in queued_summaries] == [alice]  # two memories now: a summary is asked for


@pytest.mark.integration
@pytest.mark.parametrize("row", [r for r in MATRIX if r["stored"]], ids=lambda r: f"{r['number']}-{r['outcome']}")
def test_recorded_duplicates_and_conflicts(row, client, db_session, embedder, fake_clock, monkeypatch):
    alice = user_id_of(client, register_user(client, "alice-matrix@example.com"))
    add_memory(db_session, alice, row["stored"], "slow", unit(1), category=row["raw"][0]["category"] if row["raw"] else "project")
    for text in row["saved"]:
        embedder.vectors[text] = near(1, row["similarity"][0])  # as measured with the real embedding model
    answering(monkeypatch, *row["raw"], verdict=row["verdicts"][0] if row["verdicts"] else None)
    assert row["outcome"] in run_job(db_session, alice, row["context"][-1][1]).split(",")
    assert stored(db_session, alice)[0] == row["stored"]  # never overwritten
