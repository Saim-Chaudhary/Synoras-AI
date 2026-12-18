"""Reading a project chat: what the model may suggest and what code keeps (decisions A73)."""

from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app.models.chat import Message
from app.models.project import Project
from app.models.tracking import ProjectChatDigest, ProjectSuggestion, ProjectTrackingRun
from app.rag import extraction_llm
from app.tracking import guard, service
from tests.chat_helpers import chat_settings, register_user
from tests.project_helpers import make_project, make_task
from tests.tracking_helpers import (  # noqa: F401
    add_messages,
    ask,
    fake_clock,
    item,
    project_chat_id,
    rate_limit,
    run_now,
)

pytestmark = pytest.mark.integration

TURNS = [
    ("user", "I want a database for my app."),
    ("assistant", "Use PostgreSQL. Here is the plan: create the tables first, then the login page."),
    ("user", "OK we chose PostgreSQL with FastAPI for the backend."),
    ("assistant", "Great. Run the migration and tell me if it works."),
    ("user", "The database tables are created and working, I checked them in psql."),
    ("assistant", "Perfect. Next is the login page."),
]


@pytest.fixture
def test_settings():
    return chat_settings()


@pytest.fixture
def alice(client):
    return register_user(client, "alice@example.com", "Alice")


@pytest.fixture
def setup(client, alice, db_session, fake_clock):
    project = make_project(client, alice, "Orbit")
    tables = make_task(client, alice, project["project_id"], "Create database tables")
    login = make_task(client, alice, project["project_id"], "Build login page")
    chat_id = project_chat_id(client, alice, project["project_id"])
    ids = add_messages(db_session, chat_id, TURNS)
    return {"project": project, "tables": tables, "login": login, "chat_id": chat_id, "ids": ids}


def stored(db) -> list[ProjectSuggestion]:
    return list(db.scalars(select(ProjectSuggestion).order_by(ProjectSuggestion.suggestion_id)))


def go(db_session, settings, setup, manual=False):
    return run_now(db_session, settings, setup["project"]["project_id"], setup["chat_id"], manual)


# ---------- evidence ----------


def test_a_suggestion_with_an_invented_quote_is_dropped(setup, ask, db_session, test_settings):
    ask.suggestions = [
        item("decision", "We chose MongoDB for the backend.", "we decided to use MongoDB for everything"),
        item("decision", "We chose PostgreSQL with FastAPI.", "we chose PostgreSQL with FastAPI for the backend"),
    ]
    assert go(db_session, test_settings, setup)[0] == "ok:1"
    rows = stored(db_session)
    assert [r.payload for r in rows] == ["We chose PostgreSQL with FastAPI."]
    assert rows[0].evidence_message_id == setup["ids"][2]  # found by code, not given by the model


def test_a_quote_has_to_be_long_enough_to_mean_something(setup, ask, db_session, test_settings):
    ask.suggestions = [item("note", "They use FastAPI.", "FastAPI")]
    go(db_session, test_settings, setup)
    assert stored(db_session) == []


# ---------- task_done ----------


def test_task_done_is_kept_when_the_user_says_it_works(setup, ask, db_session, test_settings):
    ask.suggestions = [item("task_done", "tables done", "The database tables are created and working", setup["tables"]["task_id"])]
    go(db_session, test_settings, setup)
    [row] = stored(db_session)
    assert (row.kind, row.task_id, row.payload) == ("task_done", setup["tables"]["task_id"], "Create database tables")


def test_task_done_for_a_task_that_does_not_exist_is_dropped(setup, ask, db_session, test_settings):
    ask.suggestions = [item("task_done", "x", "The database tables are created and working", 999999)]
    go(db_session, test_settings, setup)
    assert stored(db_session) == []


def test_task_done_cannot_use_a_task_of_another_project(client, alice, setup, ask, db_session, test_settings):
    other = make_project(client, alice, "Other")
    foreign = make_task(client, alice, other["project_id"], "Create database tables")
    ask.suggestions = [item("task_done", "x", "The database tables are created and working", foreign["task_id"])]
    go(db_session, test_settings, setup)
    assert stored(db_session) == []


def test_task_done_from_the_assistant_alone_is_dropped(setup, ask, db_session, test_settings):
    ask.suggestions = [item("task_done", "x", "Perfect. Next is the login page", setup["login"]["task_id"])]
    go(db_session, test_settings, setup)
    assert stored(db_session) == []


def test_task_done_when_the_user_says_it_is_not_finished_is_dropped(client, alice, db_session, test_settings, ask, fake_clock):
    project = make_project(client, alice, "Orbit2")
    login = make_task(client, alice, project["project_id"], "Build login page")
    chat_id = project_chat_id(client, alice, project["project_id"])
    add_messages(db_session, chat_id, [
        ("user", "I started the login page but it is not finished."),
        ("assistant", "Okay, keep going."),
        ("user", "The login form works but the session part is still missing."),
        ("assistant", "Add the token next."),
    ])
    ask.suggestions = [
        item("task_done", "x", "I started the login page but it is not finished", login["task_id"]),
        item("task_done", "x", "The login form works but the session part is still missing", login["task_id"]),
    ]
    run_now(db_session, test_settings, project["project_id"], chat_id)
    assert stored(db_session) == []


def test_task_done_needs_a_word_of_the_task_in_the_message(setup, ask, db_session, test_settings):
    ask.suggestions = [item("task_done", "x", "The database tables are created and working", setup["login"]["task_id"])]
    go(db_session, test_settings, setup)
    assert stored(db_session) == []  # that sentence is about the tables, not the login page


def test_a_decision_must_be_the_users_choice(setup, ask, db_session, test_settings):
    ask.suggestions = [item("decision", "Use PostgreSQL for the data.", "Use PostgreSQL. Here is the plan")]
    go(db_session, test_settings, setup)
    assert stored(db_session) == []


# ---------- repeats ----------


def test_a_new_task_that_already_exists_is_dropped(setup, ask, db_session, test_settings):
    ask.suggestions = [item("task_new", "Create the database tables", "create the tables first, then the login page")]
    go(db_session, test_settings, setup)
    assert stored(db_session) == []


def test_the_same_new_task_is_not_suggested_twice(setup, ask, db_session, test_settings):
    ask.suggestions = [
        item("task_new", "Run the migration", "Run the migration and tell me if it works"),
        item("task_new", "Run the migration now", "Run the migration and tell me if it works"),
    ]
    go(db_session, test_settings, setup)
    assert [r.payload for r in stored(db_session)] == ["Run the migration"]


def test_a_rejected_suggestion_never_comes_back(client, alice, setup, ask, db_session, test_settings):
    pid = setup["project"]["project_id"]
    ask.suggestions = [item("decision", "We chose PostgreSQL with FastAPI.", "we chose PostgreSQL with FastAPI for the backend")]
    go(db_session, test_settings, setup)
    [row] = stored(db_session)
    assert client.post(f"/projects/{pid}/tracking/suggestions/{row.suggestion_id}/reject", headers=alice).status_code == 200

    add_messages(db_session, setup["chat_id"], [("user", "more"), ("assistant", "ok"), ("user", "more"), ("assistant", "ok")], minutes_ago=20)
    ask.suggestions = [item("decision", "The backend uses PostgreSQL and FastAPI.", "we chose PostgreSQL with FastAPI for the backend")]
    go(db_session, test_settings, setup)
    rows = stored(db_session)
    assert len(rows) == 1 and rows[0].status == "rejected"


def test_an_accepted_idea_is_not_suggested_again(client, alice, setup, ask, db_session, test_settings):
    pid = setup["project"]["project_id"]
    ask.suggestions = [item("tech", "The backend uses FastAPI.", "we chose PostgreSQL with FastAPI for the backend")]
    go(db_session, test_settings, setup)
    [row] = stored(db_session)
    assert client.post(f"/projects/{pid}/tracking/suggestions/{row.suggestion_id}/accept", headers=alice).status_code == 200
    add_messages(db_session, setup["chat_id"], [("user", "x"), ("assistant", "y"), ("user", "x"), ("assistant", "y")], minutes_ago=20)
    ask.suggestions = [item("tech", "FastAPI is used for the backend.", "we chose PostgreSQL with FastAPI for the backend")]
    go(db_session, test_settings, setup)
    assert len(stored(db_session)) == 1


# ---------- secrets, code, names ----------


def test_secrets_and_code_never_reach_the_model_or_the_suggestions(client, alice, db_session, test_settings, ask, fake_clock):
    project = make_project(client, alice, "Secrets")
    chat_id = project_chat_id(client, alice, project["project_id"])
    key = "gsk_" + "a1B2c3D4" * 5
    add_messages(db_session, chat_id, [
        ("user", f"my api key is {key} please use it"),
        ("assistant", "I will not store it."),
        ("user", "Here is the code:\n```python\npassword_hash = secret_function()\n```\nAnd we use FastAPI for the server."),
        ("assistant", "Looks fine."),
    ])
    ask.suggestions = [
        item("tech", "The key is " + key + ".", "my api key is " + key),
        item("tech", "They use FastAPI for the server.", "we use FastAPI for the server"),
        item("solution", "x = {a: 1};", "password_hash = secret_function()"),
    ]
    run_now(db_session, test_settings, project["project_id"], chat_id, manual=True)
    prompt = ask.prompts[0]
    assert key not in prompt and "secret_function" not in prompt
    assert "[message hidden" in prompt and "[code omitted]" in prompt
    assert [r.payload for r in stored(db_session)] == ["They use FastAPI for the server."]


def test_a_name_that_is_not_in_the_chat_is_dropped(setup, ask, db_session, test_settings):
    ask.suggestions = [item("tech", "They deployed it on Kubernetes with Redis.", "we chose PostgreSQL with FastAPI for the backend")]
    go(db_session, test_settings, setup)
    assert stored(db_session) == []


def test_a_long_payload_is_dropped_not_cut(setup, ask, db_session, test_settings):
    long = "We chose PostgreSQL with FastAPI " + "and many more words " * 20
    ask.suggestions = [item("decision", long, "we chose PostgreSQL with FastAPI for the backend")]
    go(db_session, test_settings, setup)
    assert stored(db_session) == []
    assert guard.clean_payload("Use `FastAPI`.") == "Use FastAPI."


# ---------- when it runs ----------


def test_no_provider_means_nothing_happens(setup, ask, db_session):
    settings = chat_settings().model_copy(update={"project_tracking_provider": ""})
    assert go(db_session, settings, setup) == ("no_provider", None)
    assert ask.prompts == [] and db_session.scalar(select(func.count()).select_from(ProjectTrackingRun)) == 0


def test_the_provider_follows_the_memory_provider_unless_set(test_settings):
    assert test_settings.tracking_provider == "groq"
    off = test_settings.model_copy(update={"memory_extraction_provider": ""})
    assert off.tracking_provider == ""
    own = off.model_copy(update={"project_tracking_provider": "ollama"})
    assert own.tracking_provider == "ollama"


def test_a_chat_still_in_use_waits(setup, ask, db_session, test_settings, fake_clock):
    for message in db_session.scalars(select(Message).where(Message.chat_id == setup["chat_id"])):
        message.created_at = fake_clock.now() - timedelta(minutes=1)
    db_session.commit()
    word, again = go(db_session, test_settings, setup)
    assert word == "not_quiet" and 200 < again < 300
    assert ask.prompts == []


def test_too_few_new_messages_do_not_start_a_run_but_the_button_does(client, alice, db_session, test_settings, ask, fake_clock):
    project = make_project(client, alice, "Small")
    chat_id = project_chat_id(client, alice, project["project_id"])
    add_messages(db_session, chat_id, [("user", "We chose PostgreSQL with FastAPI."), ("assistant", "Good.")])
    assert run_now(db_session, test_settings, project["project_id"], chat_id)[0] == "too_few"
    assert ask.prompts == []
    ask.suggestions = [item("decision", "We chose PostgreSQL with FastAPI.", "We chose PostgreSQL with FastAPI")]
    assert run_now(db_session, test_settings, project["project_id"], chat_id, manual=True)[0] == "ok:1"


def test_the_chat_is_read_only_once(setup, ask, db_session, test_settings):
    go(db_session, test_settings, setup)
    assert go(db_session, test_settings, setup)[0] == "nothing_new"
    assert len(ask.prompts) == 1
    digest = db_session.get(ProjectChatDigest, setup["chat_id"])
    assert digest.last_message_id == setup["ids"][-1] and digest.digest


def test_the_switch_off_stops_reading(client, alice, setup, ask, db_session, test_settings):
    pid = setup["project"]["project_id"]
    assert client.patch(f"/projects/{pid}/tracking", json={"enabled": False}, headers=alice).json()["enabled"] is False
    assert go(db_session, test_settings, setup)[0] == "off"
    assert ask.prompts == []


# ---------- limits and failures ----------


def test_the_daily_limit_pauses_and_is_visible(setup, ask, db_session, test_settings, caplog):
    limited = test_settings.model_copy(update={"project_tracking_max_runs_per_day": 1})
    ask.suggestions = []
    assert go(db_session, limited, setup)[0] == "ok:0"
    add_messages(db_session, setup["chat_id"], [("user", "a"), ("assistant", "b"), ("user", "c"), ("assistant", "d")], minutes_ago=20)
    with caplog.at_level("WARNING"):
        assert go(db_session, limited, setup)[0] == "paused_cap"
    assert "paused" in caplog.text and len(ask.prompts) == 1
    project = db_session.get(Project, setup["project"]["project_id"])
    overview = service.overview(db_session, project, limited)
    assert overview["paused"] == "daily_limit" and overview["paused_message"]


def test_a_failed_run_is_logged_not_marked_read_and_retried_once(setup, ask, db_session, test_settings, caplog):
    ask.error = rate_limit()
    with caplog.at_level("WARNING"):
        word, again = go(db_session, test_settings, setup)
    assert word == "rate_limited" and again == test_settings.project_tracking_retry_minutes * 60
    assert "could not answer" in caplog.text
    digest = db_session.get(ProjectChatDigest, setup["chat_id"])
    assert digest.last_message_id == 0 and digest.retries == 1  # the same messages are tried again
    [run] = db_session.scalars(select(ProjectTrackingRun)).all()
    assert run.outcome == "rate_limited"

    word, again = go(db_session, test_settings, setup)  # the retry fails too
    assert word == "rate_limited" and again is None  # once only
    assert db_session.get(ProjectChatDigest, setup["chat_id"]).last_message_id == 0

    ask.error = None
    assert go(db_session, test_settings, setup, manual=True)[0] == "ok:0"  # the button works again
    assert db_session.get(ProjectChatDigest, setup["chat_id"]).retries == 0


def test_a_bad_answer_is_a_failed_run(setup, ask, db_session, test_settings):
    ask.error = extraction_llm.BadAnswer("no json", "m", 0.1)
    assert go(db_session, test_settings, setup)[0] == "failed"
    assert db_session.scalar(select(ProjectTrackingRun.outcome)) == "failed"


def test_the_waiting_list_has_a_cap(setup, ask, db_session, test_settings):
    capped = test_settings.model_copy(update={"project_tracking_max_pending": 1})
    ask.suggestions = [
        item("tech", "They use FastAPI.", "we chose PostgreSQL with FastAPI for the backend"),
        item("tech", "They use PostgreSQL.", "I want a database for my app"),
    ]
    go(db_session, capped, setup)
    assert len(stored(db_session)) == 1


def test_one_statement_gives_one_fact_and_a_fact_is_more_than_a_word(setup, ask, db_session, test_settings):
    quote = "we chose PostgreSQL with FastAPI for the backend"
    ask.suggestions = [
        item("tech", "PostgreSQL", quote),
        item("decision", "We chose PostgreSQL with FastAPI.", quote),
        item("tech", "They use FastAPI.", quote),
        item("tech", "They use PostgreSQL.", quote),
    ]
    go(db_session, test_settings, setup)
    assert [r.payload for r in stored(db_session)] == ["We chose PostgreSQL with FastAPI."]


def test_another_users_chat_is_not_read(client, setup, ask, db_session, test_settings):
    bob = register_user(client, "bob@example.com", "Bob")
    other = make_project(client, bob, "Bobs")
    assert run_now(db_session, test_settings, other["project_id"], setup["chat_id"])[0] == "gone"
    assert ask.prompts == []


# ---------- the Celery task ----------


def test_the_task_runs_again_only_when_the_run_asks_for_it(monkeypatch):
    from app.tracking import analysis as module
    from app.workers import tasks

    again, answers = [], iter([("not_quiet", 120.0), ("failed", None)])
    monkeypatch.setattr(module, "run", lambda *args: next(answers))
    monkeypatch.setattr(tasks.tracking_analyse_task, "apply_async", lambda **kwargs: again.append(kwargs))
    tasks.tracking_analyse_task(1, 2, False)
    tasks.tracking_analyse_task(1, 2, False)
    assert again == [{"args": [1, 2, False], "countdown": 120.0, "retry": False}]
