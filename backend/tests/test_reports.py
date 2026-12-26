"""PDF reports (FR-24): ownership, content, the summary call, limits and every error path.
The Node program is replaced here, except in one test that runs it for real."""

import json
import shutil
import subprocess
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.api import reports as reports_api
from app.core import clock
from app.models.chat import Chat, Message, Subtask
from app.models.memory import Memory, MemoryConflict, MessageMemory
from app.models.project import Project, ProjectNote, Task
from app.models.tracking import ProjectFact
from app.models.user import User
from app.models.web import MessageExtra
from app.reports import render
from app.routing.types import Tier
from tests.chat_helpers import FakeChat, chat_settings, models, register_user, unavailable  # noqa: F401

pytestmark = pytest.mark.integration


@pytest.fixture
def test_settings():
    return chat_settings()


@pytest.fixture(autouse=True)
def no_old_counts():
    reports_api._recent.clear()


@pytest.fixture
def fake_node(monkeypatch, tmp_path, test_settings):
    """Stands in for `node index.js`: remembers the JSON it was given."""
    (tmp_path / "node_modules" / "pdfkit").mkdir(parents=True)
    (tmp_path / "index.js").write_text("")
    test_settings.reports_dir = tmp_path
    node = SimpleNamespace(calls=[], results=[])

    def run(command, input=None, **kwargs):
        assert kwargs.get("shell") is not True and kwargs["timeout"] == test_settings.report_timeout_seconds
        node.calls.append(json.loads(input))
        result = node.results.pop(0) if node.results else SimpleNamespace(returncode=0, stdout=b"%PDF-fake")
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(render.shutil, "which", lambda name: "node")
    monkeypatch.setattr(render.subprocess, "run", run)
    return node


@pytest.fixture
def alice(client):
    return register_user(client, "alice@example.com", "Alice")


def owner(db, email="alice@example.com") -> int:
    return db.scalar(select(User.user_id).where(User.email == email))


def add_chat(db, user_id, text="How do I plan the demo?", answer="Make a list.", project_id=None) -> tuple[Chat, Message]:
    chat = Chat(user_id=user_id, title="Demo plan", project_id=project_id)
    db.add(chat)
    db.flush()
    db.add(Message(chat_id=chat.chat_id, sender="user", text=text))
    db.flush()
    reply = Message(chat_id=chat.chat_id, sender="assistant", text=answer, model_used="m")
    db.add(reply)
    db.flush()
    db.add(Subtask(message_id=reply.message_id, kind="reply", description="Answer", complexity="Low",
                   tier="local", model_used="llama-test", response_time=1.0, cost=0.0, tokens_in=10, tokens_out=5))
    db.commit()
    return chat, reply


def add_project(db, user_id) -> Project:
    project = Project(user_id=user_id, title="Solar Lab", description="A test bench")
    db.add(project)
    db.flush()
    db.add_all([
        Task(project_id=project.project_id, title="Buy panels", status="done"),
        Task(project_id=project.project_id, title="Wire them"),
        ProjectFact(project_id=project.project_id, kind="decision", text="Use 12 volts"),
        ProjectNote(project_id=project.project_id, kind="decision", title="Plan", content="Start small"),
    ])
    db.commit()
    return project


def ask(client, headers, **body):
    return client.post("/reports", json=body, headers=headers)


def sent(node) -> dict:
    return node.calls[-1]


def section(node, heading) -> dict:
    return next(s for s in sent(node)["sections"] if s["heading"] == heading)


def test_conversation_report(client, db_session, alice, fake_node, models):  # noqa: F811
    models[Tier.SMALL_CLOUD] = FakeChat(title="You planned a demo.")
    chat, reply = add_chat(db_session, owner(db_session))
    response = ask(client, alice, type="conversation", chat_id=chat.chat_id)
    assert response.status_code == 200, response.text
    assert response.content == b"%PDF-fake" and response.headers["content-type"] == "application/pdf"
    assert "conversation-report-" in response.headers["content-disposition"]
    assert sent(fake_node)["user"] == "Alice"
    assert section(fake_node, "Summary")["paragraphs"] == ["You planned a demo."]
    assert section(fake_node, "What you asked")["table"]["rows"][0][1] == "How do I plan the demo?"
    logged = db_session.scalar(select(Subtask).where(Subtask.kind == "report"))
    assert logged.message_id == reply.message_id and logged.tier == "small_cloud"
    assert client.get("/routing/log", headers=alice).json()["total"] == 2


def test_the_report_is_made_without_a_summary_when_no_model_answers(client, db_session, alice, fake_node, models):  # noqa: F811
    models[Tier.SMALL_CLOUD] = unavailable(Tier.SMALL_CLOUD)
    models[Tier.LOCAL] = unavailable(Tier.LOCAL)
    chat, _ = add_chat(db_session, owner(db_session))
    assert ask(client, alice, type="conversation", chat_id=chat.chat_id).status_code == 200
    assert "no written summary" in section(fake_node, "Summary")["paragraphs"][0]


def test_the_summary_input_is_capped(client, db_session, alice, fake_node, models):  # noqa: F811
    models[Tier.SMALL_CLOUD] = fake = FakeChat()
    chat, _ = add_chat(db_session, owner(db_session))
    for n in range(40):
        db_session.add(Message(chat_id=chat.chat_id, sender="user", text=f"{n} " + "word " * 600))
    db_session.commit()
    assert ask(client, alice, type="conversation", chat_id=chat.chat_id).status_code == 200
    assert len(str(fake.invoke_calls[0])) < 9000


def test_project_report(client, db_session, alice, fake_node, models):  # noqa: F811
    models[Tier.SMALL_CLOUD] = FakeChat(title="A solar bench.")
    project = add_project(db_session, owner(db_session))
    assert ask(client, alice, type="project", project_id=project.project_id).status_code == 200
    assert [row[1:3] for row in section(fake_node, "Tasks")["table"]["rows"]] == [["Buy panels", "Done"], ["Wire them", "To do"]]
    assert section(fake_node, "Decisions and notes from the chats")["table"]["rows"] == [["decision", "Use 12 volts"]]


def test_transparency_report(client, db_session, alice, fake_node, models):  # noqa: F811
    user_id = owner(db_session)
    chat, reply = add_chat(db_session, user_id)
    now = clock.now()
    memory = Memory(user_id=user_id, text="Likes short answers", type="stable", category="preference",
                    last_confirmed_at=now, created_at=now, updated_at=now, embedding=[0.1] * 768)
    db_session.add(memory)
    db_session.flush()
    db_session.add_all([
        MessageMemory(message_id=reply.message_id, memory_id=memory.memory_id),
        MemoryConflict(user_id=user_id, existing_memory_id=memory.memory_id, new_text="Likes long answers",
                       new_type="stable", new_category="preference", source_chat_id=chat.chat_id,
                       status="resolved", resolution="keep_old", created_at=now, resolved_at=now),
        MessageExtra(message_id=reply.message_id, web={"queries": ["demo checklist"], "results": [{"domain": "example.org"}]}),
    ])
    db_session.commit()
    response = ask(client, alice, type="transparency", chat_id=chat.chat_id)
    assert response.status_code == 200, response.text
    assert section(fake_node, "Memories used in replies")["table"]["rows"] == [["Likes short answers", "stable", "100%", "1"]]
    assert section(fake_node, "Conflicts you resolved")["table"]["rows"][0][2] == "Kept the old one"
    model_row = section(fake_node, "Which model answered")["table"]["rows"][0]
    assert model_row[1:5] == ["reply", "Low", "local", "llama-test"]
    assert section(fake_node, "Web searches")["table"]["rows"][0][1:] == ["demo checklist", "example.org"]
    assert any("estimates" in note for note in sent(fake_node)["notes"])
    assert not models  # no model is called for this report


def test_another_users_chat_and_project_are_not_found(client, db_session, alice, fake_node, models):  # noqa: F811
    bob = register_user(client, "bob@example.com", "Bob")
    chat, _ = add_chat(db_session, owner(db_session))
    project = add_project(db_session, owner(db_session))
    for body in ({"type": "conversation", "chat_id": chat.chat_id}, {"type": "transparency", "chat_id": chat.chat_id},
                 {"type": "project", "project_id": project.project_id},
                 {"type": "transparency", "project_id": project.project_id}):
        assert client.post("/reports", json=body, headers=bob).status_code == 404, body
        assert client.post("/reports", json=body).status_code == 401
    assert fake_node.calls == []


@pytest.mark.parametrize("body", [
    {"type": "conversation"}, {"type": "conversation", "project_id": 1}, {"type": "project", "chat_id": 1},
    {"type": "transparency", "chat_id": 1, "project_id": 1}, {"type": "other", "chat_id": 1},
])
def test_wrong_requests_are_refused(client, alice, body):
    assert client.post("/reports", json=body, headers=alice).status_code == 422


def test_no_data(client, db_session, alice, fake_node):
    chat = Chat(user_id=owner(db_session), title="Empty")
    project = Project(user_id=owner(db_session), title="Empty")
    db_session.add_all([chat, project])
    db_session.commit()
    for body in ({"type": "conversation", "chat_id": chat.chat_id}, {"type": "transparency", "chat_id": chat.chat_id},
                 {"type": "project", "project_id": project.project_id}):
        response = client.post("/reports", json=body, headers=alice)
        assert (response.status_code, response.json()["detail"]) == (409, "There is no data to report yet."), body


def test_secrets_and_unprintable_characters(client, db_session, alice, fake_node, models):  # noqa: F811
    models[Tier.SMALL_CLOUD] = FakeChat()
    chat, _ = add_chat(db_session, owner(db_session), text="my password is hunter2222")
    db_session.add(Message(chat_id=chat.chat_id, sender="user", text="a → b \U0001F600 \x07"))
    db_session.commit()
    assert ask(client, alice, type="conversation", chat_id=chat.chat_id).status_code == 200
    rows = [row[1] for row in section(fake_node, "What you asked")["table"]["rows"]]
    assert rows == [render.HIDDEN, "a -> b ?"]
    assert render.REPLACED_NOTE in sent(fake_node)["notes"]
    assert "hunter2222" not in json.dumps(sent(fake_node))


def test_node_errors(client, db_session, alice, fake_node, monkeypatch):
    chat, _ = add_chat(db_session, owner(db_session))
    body = {"type": "transparency", "chat_id": chat.chat_id}
    broken = SimpleNamespace(returncode=1, stdout=b"")
    fake_node.results = [broken]  # fails once: the retry works
    assert client.post("/reports", json=body, headers=alice).status_code == 200
    assert len(fake_node.calls) == 2
    fake_node.results = [broken, subprocess.TimeoutExpired("node", 30)]
    response = client.post("/reports", json=body, headers=alice)
    assert (response.status_code, response.json()["detail"]) == (502, "Report generation failed, retry.")
    monkeypatch.setattr(render.shutil, "which", lambda name: None)
    response = client.post("/reports", json=body, headers=alice)
    assert response.status_code == 503 and response.json()["detail"].startswith("Node not available")


def test_rate_limit_is_per_user(client, db_session, alice, fake_node, test_settings):
    test_settings.reports_per_hour = 2
    chat, _ = add_chat(db_session, owner(db_session))
    body = {"type": "transparency", "chat_id": chat.chat_id}
    assert [client.post("/reports", json=body, headers=alice).status_code for _ in range(3)] == [200, 200, 429]


@pytest.mark.skipif(
    shutil.which("node") is None or not (chat_settings().reports_dir / "node_modules" / "pdfkit").is_dir(),
    reason="Node or reports/node_modules is missing",
)
def test_the_real_node_program_makes_a_pdf():
    rows = [[f"row {n}", "text " * 30] for n in range(80)]  # long enough for several pages
    pdf = render.render_pdf(
        {"title": "T", "user": "U", "date": "1 Jan 2027", "notes": ["n"], "sections": [
            {"heading": "H", "paragraphs": ["p"], "bullets": ["b"],
             "table": {"columns": ["A", "B"], "widths": [60, "*"], "rows": rows}},
        ]},
        chat_settings(),
    )
    assert pdf.startswith(b"%PDF") and pdf.rstrip().endswith(b"%%EOF")
    assert pdf.count(b"/Type /Page\n") >= 2
