"""Accepting, rejecting, the project state, the chat prompt and who may see what (decisions A74 to A78)."""

from contextlib import nullcontext

import pytest
from sqlalchemy import func, select

from app.services import project_context
from app.models.chat import Chat
from app.models.project import Project, Task
from app.models.tracking import (
    ProjectChatDigest,
    ProjectFact,
    ProjectState,
    ProjectSuggestion,
    ProjectTrackingRun,
)
from app.models.user import User
from app.routing.types import Tier
from app.tracking import guard, service, state
from tests.chat_helpers import LOW, FakeChat, chat_settings, models, read_events, register_user, send  # noqa: F401
from tests.project_helpers import make_project, make_task, move_task
from tests.tracking_helpers import add_messages, fake_clock, project_chat_id, writer  # noqa: F401

pytestmark = pytest.mark.integration


@pytest.fixture
def test_settings():
    return chat_settings()


@pytest.fixture
def alice(client):
    return register_user(client, "alice@example.com", "Alice")


@pytest.fixture
def bob(client):
    return register_user(client, "bob@example.com", "Bob")


@pytest.fixture
def project(client, alice):
    return make_project(client, alice, "Orbit")


def my_id(client, headers) -> int:
    return client.get("/auth/me", headers=headers).json()["user_id"]


def base(project) -> str:
    return f"/projects/{project['project_id']}/tracking"


def suggest(db, project, kind="decision", payload="We chose PostgreSQL.", task_id=None, status="pending", chat_id=None):
    row = ProjectSuggestion(
        project_id=project["project_id"], chat_id=chat_id, kind=kind, payload=payload, task_id=task_id,
        evidence="we chose PostgreSQL for it", status=status, content_hash=guard.content_hash(kind, payload, task_id),
    )
    db.add(row)
    db.commit()
    return row


def tasks_of(client, alice, project):
    return {t["title"]: t["status"] for t in client.get(f"/projects/{project['project_id']}/tasks", headers=alice).json()}


# ---------- accept and reject ----------


def test_accepting_task_done_moves_the_task_like_a_manual_change(client, alice, project, db_session):
    task = make_task(client, alice, project["project_id"], "Create database tables")
    row = suggest(db_session, project, "task_done", "Create database tables", task["task_id"])
    response = client.post(f"{base(project)}/suggestions/{row.suggestion_id}/accept", headers=alice)
    assert response.status_code == 200 and response.json()["status"] == "accepted"
    assert tasks_of(client, alice, project) == {"Create database tables": "done"}
    assert client.get(f"/projects/{project['project_id']}", headers=alice).json()["progress"]["percent_done"] == 100


def test_accepting_task_new_adds_a_todo_task(client, alice, project, db_session):
    row = suggest(db_session, project, "task_new", "Write the tests")
    assert client.post(f"{base(project)}/suggestions/{row.suggestion_id}/accept", headers=alice).status_code == 200
    assert tasks_of(client, alice, project) == {"Write the tests": "todo"}


def test_accepting_a_decision_with_edited_text_saves_the_edit(client, alice, project, db_session):
    row = suggest(db_session, project)
    response = client.post(f"{base(project)}/suggestions/{row.suggestion_id}/accept", json={"text": "We chose PostgreSQL 18."}, headers=alice)
    assert response.status_code == 200 and response.json()["payload"] == "We chose PostgreSQL 18."
    [fact] = client.get(f"{base(project)}/facts", headers=alice).json()["items"]
    assert (fact["kind"], fact["text"], fact["edited"]) == ("decision", "We chose PostgreSQL 18.", True)


def test_an_edit_with_code_or_a_secret_is_refused(client, alice, project, db_session):
    row = suggest(db_session, project)
    for bad in ("x = {a: 1};", "the password is hunter2hunter2", "```print(1)```"):
        assert client.post(f"{base(project)}/suggestions/{row.suggestion_id}/accept", json={"text": bad}, headers=alice).status_code == 422
    assert client.get(f"{base(project)}/facts", headers=alice).json()["total"] == 0


def test_a_suggestion_is_decided_only_once(client, alice, project, db_session):
    row = suggest(db_session, project)
    url = f"{base(project)}/suggestions/{row.suggestion_id}"
    assert client.post(url + "/reject", headers=alice).status_code == 200
    assert client.post(url + "/accept", headers=alice).status_code == 409
    assert client.post(url + "/reject", headers=alice).status_code == 409


def test_task_done_for_a_deleted_task_cannot_be_accepted(client, alice, project, db_session):
    task = make_task(client, alice, project["project_id"], "Old task")
    row = suggest(db_session, project, "task_done", "Old task", task["task_id"])
    client.delete(f"/projects/{project['project_id']}/tasks/{task['task_id']}", headers=alice)
    assert client.post(f"{base(project)}/suggestions/{row.suggestion_id}/accept", headers=alice).status_code == 409


def test_reject_keeps_the_row_and_its_hash(client, alice, project, db_session):
    row = suggest(db_session, project)
    client.post(f"{base(project)}/suggestions/{row.suggestion_id}/reject", headers=alice)
    db_session.refresh(row)
    assert row.status == "rejected" and row.decided_at is not None and row.content_hash
    assert client.get(f"{base(project)}/suggestions", headers=alice).json()["total"] == 0  # pending only by default
    assert client.get(f"{base(project)}/suggestions?status=rejected", headers=alice).json()["total"] == 1


def test_accept_all(client, alice, project, db_session):
    task = make_task(client, alice, project["project_id"], "Build login page")
    suggest(db_session, project, "task_done", "Build login page", task["task_id"])
    suggest(db_session, project, "tech", "They use FastAPI.")
    suggest(db_session, project, "task_new", "Write tests")
    assert client.post(f"{base(project)}/suggestions/accept-all", headers=alice).json() == {"accepted": 3, "failed": 0}
    assert tasks_of(client, alice, project) == {"Build login page": "done", "Write tests": "todo"}
    assert client.get(f"{base(project)}", headers=alice).json()["pending_count"] == 0


def test_suggestion_lists_are_paged(client, alice, project, db_session):
    for number in range(5):
        suggest(db_session, project, "note", f"Note number {number} here.")
    page = client.get(f"{base(project)}/suggestions?limit=2&offset=2", headers=alice).json()
    assert len(page["items"]) == 2 and page["total"] == 5
    assert client.get(f"{base(project)}/suggestions?limit=1000", headers=alice).status_code == 422


def test_the_item_limit_stops_accepting(client, alice, project, db_session, test_settings):
    test_settings.project_tracking_max_facts = 1
    one, two = suggest(db_session, project, "tech", "They use FastAPI."), suggest(db_session, project, "tech", "They use Redis.")
    assert client.post(f"{base(project)}/suggestions/{one.suggestion_id}/accept", headers=alice).status_code == 200
    assert client.post(f"{base(project)}/suggestions/{two.suggestion_id}/accept", headers=alice).status_code == 429


# ---------- check this chat now ----------


def test_check_this_chat(client, alice, project, monkeypatch):
    sent = []
    monkeypatch.setattr(service, "enqueue_check", lambda *args: sent.append(args))
    chat_id = project_chat_id(client, alice, project["project_id"])
    response = client.post(f"{base(project)}/chats/{chat_id}/check", headers=alice)
    assert response.status_code == 202 and response.json() == {"status": "queued"}
    assert sent == [(project["project_id"], chat_id)]


def test_check_refuses_a_chat_of_another_project_and_a_paused_state(client, alice, project, db_session, test_settings, monkeypatch):
    monkeypatch.setattr(service, "enqueue_check", lambda *args: None)
    other = make_project(client, alice, "Other")
    foreign = project_chat_id(client, alice, other["project_id"])
    assert client.post(f"{base(project)}/chats/{foreign}/check", headers=alice).status_code == 404
    personal = client.post("/chats", headers=alice).json()["chat_id"]
    assert client.post(f"{base(project)}/chats/{personal}/check", headers=alice).status_code == 404

    chat_id = project_chat_id(client, alice, project["project_id"])
    test_settings.project_tracking_max_runs_per_day = 0
    assert client.post(f"{base(project)}/chats/{chat_id}/check", headers=alice).status_code == 429
    test_settings.project_tracking_max_runs_per_day = 30
    client.patch(base(project), json={"enabled": False}, headers=alice)
    assert client.post(f"{base(project)}/chats/{chat_id}/check", headers=alice).status_code == 409


def test_the_overview_says_when_tracking_is_paused(client, alice, project, db_session, fake_clock):
    from tests.tracking_helpers import START

    db_session.add(ProjectTrackingRun(user_id=my_id(client, alice), project_id=project["project_id"], started_at=START, outcome="rate_limited"))
    db_session.commit()
    overview = client.get(base(project), headers=alice).json()
    assert overview["paused"] == "provider_limit" and "try again later" in overview["paused_message"].lower()
    fake_clock.advance(1)  # a day later nothing is paused any more
    assert client.get(base(project), headers=alice).json()["paused"] is None


# ---------- facts ----------


def test_facts_can_be_edited_and_deleted(client, alice, project, db_session):
    row = suggest(db_session, project, "tech", "They use FastAPI.")
    client.post(f"{base(project)}/suggestions/{row.suggestion_id}/accept", headers=alice)
    [fact] = client.get(f"{base(project)}/facts?kind=tech", headers=alice).json()["items"]
    url = f"{base(project)}/facts/{fact['fact_id']}"
    assert client.patch(url, json={"text": "They use FastAPI 0.115."}, headers=alice).json()["edited"] is True
    assert client.patch(url, json={"text": "def f(): return 1;"}, headers=alice).status_code == 422
    assert client.delete(url, headers=alice).status_code == 204
    assert client.get(f"{base(project)}/facts", headers=alice).json()["total"] == 0
    assert client.delete(url, headers=alice).status_code == 404


# ---------- the project state ----------


def accept(client, alice, db, project, kind, payload):
    row = suggest(db, project, kind, payload)
    assert client.post(f"{base(project)}/suggestions/{row.suggestion_id}/accept", headers=alice).status_code == 200


def test_the_state_is_made_only_from_accepted_items_and_the_board(client, alice, project, db_session, test_settings):
    make_task(client, alice, project["project_id"], "Build login page")
    done = make_task(client, alice, project["project_id"], "Create database tables")
    move_task(client, alice, project["project_id"], done["task_id"], "done")
    accept(client, alice, db_session, project, "decision", "We chose PostgreSQL.")
    accept(client, alice, db_session, project, "tech", "They use FastAPI.")
    suggest(db_session, project, "decision", "Something that is still waiting.")  # pending: must not appear
    chat_id = project_chat_id(client, alice, project["project_id"])
    add_messages(db_session, chat_id, [("user", "Raw chat words about Kubernetes stay out.")])

    shown = client.get(f"{base(project)}/state", headers=alice).json()
    assert shown["built"] == ["Create database tables"] and shown["left"] == ["Build login page"]
    assert shown["decisions"] == ["We chose PostgreSQL."] and shown["tech"] == ["They use FastAPI."]
    assert "waiting" not in str(shown) and "Kubernetes" not in str(shown) and shown["method"] == "plain"


def test_a_change_on_the_board_shows_in_the_state_at_once(client, alice, project):
    task = make_task(client, alice, project["project_id"], "Write tests")
    assert client.get(f"{base(project)}/state", headers=alice).json()["left"] == ["Write tests"]
    move_task(client, alice, project["project_id"], task["task_id"], "done")
    assert client.get(f"{base(project)}/state", headers=alice).json()["built"] == ["Write tests"]


def test_the_model_version_is_used_only_if_it_passes_the_checks(client, alice, project, db_session, test_settings, writer):
    done = make_task(client, alice, project["project_id"], "Create database tables")
    move_task(client, alice, project["project_id"], done["task_id"], "done")
    make_task(client, alice, project["project_id"], "Build login page")
    accept(client, alice, db_session, project, "decision", "We chose PostgreSQL.")
    factory = lambda: nullcontext(db_session)  # noqa: E731

    good = state.Sections(built=["The database tables are created."], left=["The login page is still to build."], decisions=["PostgreSQL was chosen."], tech=[])
    writer.sections = good
    assert state.run(factory, test_settings, project["project_id"]) == "model"
    shown = client.get(f"{base(project)}/state", headers=alice).json()
    assert shown["method"] == "model" and shown["built"] == ["The database tables are created."]
    assert writer.shown[-1] == (["We chose PostgreSQL."], ["Create database tables", "Build login page"])  # only the lists

    for bad in (
        state.Sections(built=[], left=[], decisions=["PostgreSQL and Kubernetes 1.30 were chosen."], tech=[]),  # new names
        state.Sections(built=[], left=["Create database tables"], decisions=[], tech=[]),  # a done task as left
        state.Sections(built=["Build login page"], left=[], decisions=[], tech=[]),  # an open task as built
        state.Sections(built=[], left=[], decisions=["PostgreSQL " * 300], tech=[]),  # too long
    ):
        db_session.get(ProjectState, project["project_id"]).source_hash = ""  # force a rewrite
        db_session.commit()
        writer.sections = bad
        assert state.run(factory, test_settings, project["project_id"]) == "plain"
        assert client.get(f"{base(project)}/state", headers=alice).json()["method"] == "plain"


def test_accepting_asks_for_one_new_state_job(client, alice, project, db_session, queued_states):
    accept(client, alice, db_session, project, "decision", "We chose PostgreSQL.")
    accept(client, alice, db_session, project, "tech", "They use FastAPI.")
    assert len(queued_states) >= 1 and queued_states[0][0] == project["project_id"]


def test_refresh(client, alice, project, db_session, queued_states):
    accept(client, alice, db_session, project, "decision", "We chose PostgreSQL.")
    before = len(queued_states)
    response = client.post(f"{base(project)}/state/refresh", headers=alice)
    assert response.status_code == 200 and response.json()["decisions"] == ["We chose PostgreSQL."]
    assert len(queued_states) == before + 1


def test_no_model_means_the_plain_state_only(client, alice, project, db_session, queued_states):
    settings = chat_settings().model_copy(update={"project_tracking_provider": ""})
    row = suggest(db_session, project)
    from app.core.config import get_settings
    from app.main import app

    app.dependency_overrides[get_settings] = lambda: settings
    assert client.post(f"{base(project)}/suggestions/{row.suggestion_id}/accept", headers=alice).status_code == 200
    assert queued_states == [] and client.get(f"{base(project)}/state", headers=alice).json()["decisions"] == ["We chose PostgreSQL."]


# ---------- the chat prompt ----------


def system_of(fake: FakeChat, call: int = 0) -> str:
    return fake.stream_calls[call][0]["content"]


def test_the_state_reaches_only_the_chats_of_its_own_project(client, alice, project, db_session, models):
    fake = FakeChat(replies=(("a",), ("b",), ("c",), ("d",)))
    models[Tier.LOCAL] = fake
    accept(client, alice, db_session, project, "decision", "We chose PostgreSQL.")
    other = make_project(client, alice, "Other project")
    accept(client, alice, db_session, other, "decision", "We chose MongoDB instead.")
    own = project_chat_id(client, alice, project["project_id"])
    sibling = project_chat_id(client, alice, project["project_id"])
    elsewhere = project_chat_id(client, alice, other["project_id"])
    normal = client.post("/chats", headers=alice).json()["chat_id"]

    status, events = send(client, alice, own, LOW)
    assert status == 200 and ("project_state_used", {"project_id": project["project_id"]}) in events
    assert "PROJECT STATE" in system_of(fake, 0) and "We chose PostgreSQL." in system_of(fake, 0)
    assert "MongoDB" not in system_of(fake, 0)

    send(client, alice, elsewhere, LOW)
    assert "We chose MongoDB instead." in system_of(fake, 1) and "PostgreSQL" not in system_of(fake, 1)

    _, events = send(client, alice, normal, LOW)
    assert "PROJECT STATE" not in system_of(fake, 2) and "PostgreSQL" not in system_of(fake, 2)
    assert "project_state_used" not in [name for name, _ in events]

    _, events = send(client, alice, sibling, LOW)  # a NEW chat in the same project gets it too
    assert "We chose PostgreSQL." in system_of(fake, 3)


def test_the_project_rule_is_in_every_project_chat(client, alice, project, models):
    fake = FakeChat()
    models[Tier.LOCAL] = fake
    send(client, alice, project_chat_id(client, alice, project["project_id"]), LOW)
    assert "do not guess" in system_of(fake) and "PROJECT STATE" not in system_of(fake)  # nothing accepted yet


def test_the_switch_removes_the_block_and_the_event(client, alice, project, db_session, models):
    fake = FakeChat(replies=(("a",), ("b",)))
    models[Tier.LOCAL] = fake
    accept(client, alice, db_session, project, "decision", "We chose PostgreSQL.")
    chat_id = project_chat_id(client, alice, project["project_id"])
    client.patch(base(project), json={"enabled": False}, headers=alice)
    _, events = send(client, alice, chat_id, LOW)
    assert "PROJECT STATE" not in system_of(fake) and "project_state_used" not in [n for n, _ in events]
    client.patch(base(project), json={"enabled": True}, headers=alice)
    send(client, alice, chat_id, LOW)
    assert "PROJECT STATE" in system_of(fake, 1)


def test_the_block_is_cut_to_the_budget_and_the_open_tasks_come_first(client, alice, project, db_session, test_settings):
    make_task(client, alice, project["project_id"], "Write the final report")
    for number in range(40):
        accept(client, alice, db_session, project, "tech", f"They use library number {number} for the thing, with a long reason.")
    accept(client, alice, db_session, project, "decision", "We chose PostgreSQL.")
    row = db_session.get(Project, project["project_id"])
    block = project_context.build(db_session, row, 0, test_settings).system
    assert len(block) <= test_settings.project_context_tokens * 4 + 200
    assert "Task 1 [To Do]: Write the final report" in block and "We chose PostgreSQL." in block
    assert "library number 0 " not in block  # the oldest facts are the first to go


def test_a_chat_reply_in_a_project_asks_for_one_waiting_job(client, alice, project, models, queued_tracking_jobs):
    models[Tier.LOCAL] = FakeChat(replies=(("a",), ("b",)))
    chat_id = project_chat_id(client, alice, project["project_id"])
    send(client, alice, chat_id, LOW)
    send(client, alice, chat_id, LOW)
    assert queued_tracking_jobs == [(project["project_id"], chat_id, 5 * 60 + 5)]  # one job, not two


def test_normal_chats_and_a_switched_off_project_ask_for_no_job(client, alice, project, models, queued_tracking_jobs):
    models[Tier.LOCAL] = FakeChat(replies=(("a",), ("b",)))
    send(client, alice, client.post("/chats", headers=alice).json()["chat_id"], LOW)
    client.patch(base(project), json={"enabled": False}, headers=alice)
    send(client, alice, project_chat_id(client, alice, project["project_id"]), LOW)
    assert queued_tracking_jobs == []


# ---------- who may see what ----------


def test_another_user_gets_404_on_everything(client, alice, bob, project, db_session):
    row = suggest(db_session, project)
    chat_id = project_chat_id(client, alice, project["project_id"])
    url = base(project)
    for method, path, body in (
        ("get", "", None), ("patch", "", {"enabled": False}), ("get", "/suggestions", None),
        ("post", f"/suggestions/{row.suggestion_id}/accept", None), ("post", f"/suggestions/{row.suggestion_id}/reject", None),
        ("post", "/suggestions/accept-all", None), ("post", f"/chats/{chat_id}/check", None), ("get", "/facts", None),
        ("patch", "/facts/1", {"text": "A fact here."}), ("delete", "/facts/1", None), ("get", "/state", None), ("post", "/state/refresh", None),
    ):
        response = getattr(client, method)(url + path, headers=bob, **({"json": body} if body is not None else {}))
        assert response.status_code == 404, (method, path, response.status_code)
    assert client.get(url + "/suggestions", headers=alice).json()["total"] == 1  # nothing changed


def test_endpoints_need_a_login(client, project):
    assert client.get(base(project)).status_code == 401


def test_a_suggestion_cannot_be_reached_through_another_project(client, alice, project, db_session):
    other = make_project(client, alice, "Other")
    row = suggest(db_session, project)
    assert client.post(f"{base(other)}/suggestions/{row.suggestion_id}/accept", headers=alice).status_code == 404


# ---------- deleting ----------


def count(db, model, project):
    """Rows of this table for this project (the real database may hold other projects)."""
    return db.scalar(select(func.count()).select_from(model).where(model.project_id == project["project_id"]))


def fill(client, alice, db, project):
    user_id = my_id(client, alice)
    task = make_task(client, alice, project["project_id"], "Create database tables")
    chat_id = project_chat_id(client, alice, project["project_id"])
    accept(client, alice, db, project, "decision", "We chose PostgreSQL.")
    suggest(db, project, "task_done", "Create database tables", task["task_id"], chat_id=chat_id)
    db.add(ProjectChatDigest(chat_id=chat_id, project_id=project["project_id"]))
    db.add(ProjectTrackingRun(user_id=user_id, project_id=project["project_id"], started_at=db.scalar(select(func.now())), outcome="ok"))
    db.commit()


def test_deleting_a_project_deletes_everything_tracked(client, alice, project, db_session):
    fill(client, alice, db_session, project)
    assert all(count(db_session, m, project) >= 1 for m in (ProjectFact, ProjectSuggestion, ProjectState, ProjectChatDigest, ProjectTrackingRun))
    assert client.delete(f"/projects/{project['project_id']}", headers=alice).status_code == 204
    assert all(count(db_session, m, project) == 0 for m in (ProjectFact, ProjectSuggestion, ProjectState, ProjectChatDigest, ProjectTrackingRun))


def test_deleting_the_user_deletes_everything_tracked(client, alice, project, db_session):
    fill(client, alice, db_session, project)
    db_session.delete(db_session.get(User, my_id(client, alice)))
    db_session.commit()
    assert all(count(db_session, m, project) == 0 for m in (ProjectFact, ProjectSuggestion, ProjectState, ProjectChatDigest, ProjectTrackingRun))


def test_deleting_a_chat_keeps_the_accepted_facts(client, alice, project, db_session):
    chat_id = project_chat_id(client, alice, project["project_id"])
    row = suggest(db_session, project, "tech", "They use FastAPI.", chat_id=chat_id)
    client.post(f"{base(project)}/suggestions/{row.suggestion_id}/accept", headers=alice)
    assert client.delete(f"/chats/{chat_id}", headers=alice).status_code == 204
    [fact] = client.get(f"{base(project)}/facts", headers=alice).json()["items"]
    assert fact["source_chat_id"] is None and db_session.get(Chat, chat_id) is None


def test_a_task_change_that_accept_makes_survives_a_task_delete_of_another_suggestion(client, alice, project, db_session):
    task = make_task(client, alice, project["project_id"], "Build login page")
    row = suggest(db_session, project, "task_done", "Build login page", task["task_id"])
    client.delete(f"/projects/{project['project_id']}/tasks/{task['task_id']}", headers=alice)
    db_session.refresh(row)
    assert row.task_id is None and db_session.scalar(select(func.count()).select_from(Task).where(Task.project_id == project["project_id"])) == 0
