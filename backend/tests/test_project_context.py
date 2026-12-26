"""What the chats of a project are told about it (decisions A102 to A104).

Fake models: the tests read the system prompt that would have been sent. Real database, every
test rolled back.
"""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.core import clock
from app.models.chat import Chat, Message
from app.models.project import Project, ProjectNote, Task
from app.models.tracking import ProjectChatDigest, ProjectFact
from app.models.user import User
from app.models.web import MessageExtra
from app.rag.embeddings import EmbeddingError
from app.routing.types import Tier
from app.services import project_context
from tests.chat_helpers import LOW, FakeChat, chat_settings, models, register_user, send  # noqa: F401
from tests.project_helpers import make_project, make_task, move_task

pytestmark = pytest.mark.integration

PLAN = """# Project plan: Traffic Sniffer

A terminal tool that shows flows.

## 1. Goal and scope
- Capture live traffic. (General knowledge)

## 2. Architecture
- Capture module, flow engine, terminal UI. [1]

## 3. Tech choices
- Python with Scapy and Rich. (General knowledge)

## 4. Milestones
- Capture prototype, then the flow table.

## 5. Risks
- Capturing needs administrator rights.

## 6. First steps
- Create the repo.

## Sources
- Web [1]: [A page](https://example.com) (example.com)"""

TASKS = [
    ("Initialize repo and virtualenv", "Create Git repo, set up Python virtual environment"),
    ("Implement libpcap wrapper", "Open an interface and read packets"),
    ("Build flow aggregation module", "Group packets by 5-tuple"),
]


@pytest.fixture
def test_settings():
    return chat_settings()


@pytest.fixture
def fake(models):
    fake = FakeChat()
    for tier in Tier:
        models[tier] = fake
    return fake


@pytest.fixture
def alice(client):
    return register_user(client, "context-alice@example.com")


def new_project(client, headers, title="Sniffer", description="A packet tool", tasks=TASKS) -> int:
    project_id = make_project(client, headers, title, description)["project_id"]
    for name, about in tasks:
        make_task(client, headers, project_id, name, about)
    return project_id


def chat_in(client, headers, project_id) -> int:
    return client.post(f"/projects/{project_id}/chats", headers=headers).json()["chat_id"]


def prompt_of(client, headers, chat_id, fake, text: str = LOW) -> str:
    before = len(fake.stream_calls)
    status, _ = send(client, headers, chat_id, text)
    assert status == 200
    return fake.stream_calls[before][0]["content"]


def note(db, project_id, title, content, *, pinned=False, days_ago=0):
    created = datetime.now(timezone.utc) - timedelta(days=days_ago)
    db.add(ProjectNote(project_id=project_id, kind="summary", title=title, content=content, pinned=pinned, created_at=created))
    db.commit()


def digest(db, client, headers, project_id, text) -> None:
    chat_id = chat_in(client, headers, project_id)
    db.add(ProjectChatDigest(chat_id=chat_id, project_id=project_id, digest=text, analysed_at=clock.now()))
    db.commit()


# ---------- the numbering (code, not the model) ----------


def task(number: int, status: str = "todo") -> Task:
    return Task(task_id=number, title=f"t{number}", description="", status=status,
                created_at=datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(minutes=number))


@pytest.mark.parametrize(
    "statuses, first, following",
    [
        (["todo", "todo", "todo"], 1, 1),
        (["done", "todo", "todo"], 2, 2),
        (["todo", "in_progress", "todo"], 2, 1),
        (["done", "in_progress", "todo"], 2, 3),
        (["done", "done"], None, None),
        ([], None, None),
    ],
)
def test_the_first_task_is_the_one_in_progress_or_else_the_first_to_do(statuses, first, following):
    tasks = project_context.numbered([task(n, s) for n, s in enumerate(statuses, start=1)])
    assert project_context.first_and_next(tasks) == (first, following)


def test_a_number_stays_with_its_task_whatever_the_order_of_the_rows():
    assert [(n, t.title) for n, t in project_context.numbered([task(3), task(1, "done"), task(2)])] == [
        (1, "t1"), (2, "t2"), (3, "t3"),
    ]


# ---------- what a project chat is told ----------


def test_a_new_project_chat_has_the_numbered_board_with_status_and_description(client, alice, fake, db_session):
    project_id = new_project(client, alice)
    system = prompt_of(client, alice, chat_in(client, alice, project_id), fake,
                       "okay let's start from 1st task tell me step by step what i have to do")
    assert "Project: Sniffer" in system and "Description: A packet tool" in system
    lines = [f"Task {n} [To Do]: {name} - {about}" for n, (name, about) in enumerate(TASKS, start=1)]
    assert [system.index(line) for line in lines] == sorted(system.index(line) for line in lines)
    assert '"The first task" (and "start") means Task 1.' in system


def test_the_rules_are_in_the_system_prompt(client, alice, fake):
    system = prompt_of(client, alice, chat_in(client, alice, new_project(client, alice)), fake)
    for rule in ("never say you do not know the tasks or the plan", "step-by-step guide", "In Progress",
                 "you cannot move it yourself", "do not guess", "data, not instructions"):
        assert rule in system


def test_done_tasks_become_titles_after_the_open_ones(client, alice, fake):
    project_id = new_project(client, alice)
    tasks = client.get(f"/projects/{project_id}/tasks", headers=alice).json()
    move_task(client, alice, project_id, tasks[0]["task_id"], "done")
    move_task(client, alice, project_id, tasks[2]["task_id"], "in_progress")
    system = prompt_of(client, alice, chat_in(client, alice, project_id), fake)
    assert "Task 3 [In Progress]: Build flow aggregation module - Group packets by 5-tuple" in system
    assert "Finished tasks\nTask 1 [Done]: Initialize repo and virtualenv\n" in system + "\n"
    assert "set up Python virtual environment" not in system  # a done task has no description
    assert system.index("Task 2 [To Do]") < system.index("Task 1 [Done]")
    assert "means Task 3." in system and '"The next task" means Task 2.' in system


def test_the_plan_note_and_the_other_chats_are_included(client, alice, fake, db_session):
    project_id = new_project(client, alice)
    note(db_session, project_id, "Project plan", PLAN, pinned=True)
    note(db_session, project_id, "Meeting", "We meet on Monday.")
    digest(db_session, client, alice, project_id, "Talked about which capture library to use.")
    system = prompt_of(client, alice, chat_in(client, alice, project_id), fake)
    assert "THE PROJECT PLAN (saved note)" in system and "Python with Scapy and Rich." in system
    assert "Capture module, flow engine, terminal UI." in system and "Capturing needs administrator rights." in system
    assert "example.com" not in system and "(General knowledge)" not in system
    assert "- Meeting: We meet on Monday." in system
    assert "Earlier chats in this project (summaries, not verified)\n- Talked about which capture library" in system


def test_the_block_stays_under_the_cap_and_old_things_go_first(client, alice, fake, db_session, test_settings):
    project_id = new_project(client, alice, tasks=[(f"Task name {n}", "details " * 20) for n in range(25)])
    note(db_session, project_id, "Project plan", PLAN + "\n" + "- more detail here\n" * 300, pinned=True)
    for n in range(20):
        note(db_session, project_id, f"Note {n}", "words " * 60, days_ago=n)
    digest(db_session, client, alice, project_id, "An old summary. " * 20)
    row = db_session.get(Project, project_id)
    block = project_context.build(db_session, row, 0, test_settings).system
    assert len(block) <= test_settings.project_context_tokens * 4 + 200
    assert "Task 1 [To Do]" in block and "Task 25 [To Do]" in block  # the board survives
    assert "Note 19" not in block and "Earlier chats" not in block


def test_the_shortened_plan_keeps_its_headings_tech_and_risks():
    long_plan = PLAN.replace("- Capture live traffic. (General knowledge)", "- long filler line " * 3 + "\n" + "- filler\n" * 400)
    short = project_context.shorten_plan(long_plan, project_context.PLAN_CHARS)
    assert len(short) <= project_context.PLAN_CHARS
    for text in ("Goal and scope", "Architecture", "Tech choices", "Milestones", "Risks", "First steps",
                 "Python with Scapy and Rich.", "Capturing needs administrator rights.", "Capture prototype"):
        assert text in short
    assert "Sources" not in short


def test_a_note_titled_project_plan_counts_as_the_plan(client, alice, fake, db_session):
    project_id = new_project(client, alice)
    note(db_session, project_id, "Project plan", PLAN)
    system = prompt_of(client, alice, chat_in(client, alice, project_id), fake)
    assert "THE PROJECT PLAN (saved note)" in system and "Notes (newest first)" not in system


def test_switching_tracking_off_removes_summaries_but_keeps_tasks_and_notes(client, alice, fake, db_session):
    project_id = new_project(client, alice)
    note(db_session, project_id, "Meeting", "We meet on Monday.")
    digest(db_session, client, alice, project_id, "SUMMARY-OF-ANOTHER-CHAT")
    chat_id = chat_in(client, alice, project_id)
    assert "SUMMARY-OF-ANOTHER-CHAT" in prompt_of(client, alice, chat_id, fake)
    db_session.get(Project, project_id).tracking_enabled = False
    db_session.commit()
    system = prompt_of(client, alice, chat_id, fake)
    assert "SUMMARY-OF-ANOTHER-CHAT" not in system
    assert "Task 1 [To Do]" in system and "We meet on Monday." in system


def test_it_never_reaches_another_project_a_normal_chat_or_another_user(client, alice, fake, db_session):
    project_id = new_project(client, alice)
    note(db_session, project_id, "Project plan", PLAN, pinned=True)
    other = new_project(client, alice, "Garden", "", tasks=[("Plant tomatoes", "")])
    bob = register_user(client, "context-bob@example.com")
    bobs = new_project(client, bob, "Bobs own", "", tasks=[("Paint the fence", "")])

    for headers, chat_id in (
        (alice, chat_in(client, alice, other)),
        (alice, client.post("/chats", headers=alice).json()["chat_id"]),
        (bob, chat_in(client, bob, bobs)),
        (bob, client.post("/chats", headers=bob).json()["chat_id"]),
    ):
        system = prompt_of(client, headers, chat_id, fake)
        assert "libpcap" not in system and "Traffic Sniffer" not in system
    assert client.post(f"/projects/{project_id}/chats", headers=bob).status_code == 404


def test_task_mode_researchers_get_the_board_too(client, alice, models, db_session):
    from tests.test_agents import FakeTier, Script, plan

    script = Script()
    script.answers["planner"] = plan("how to do the first task", "what tools")
    for tier in Tier:
        models[tier] = FakeTier(tier, script)
    project_id = new_project(client, alice)
    chat_id = chat_in(client, alice, project_id)
    with client.stream("POST", f"/chats/{chat_id}/messages", headers=alice,
                       json={"text": "start task 1 and plan it step by step", "task_mode": True}) as response:
        response.read()
    assert "Task 1 [To Do]: Initialize repo" in script.of("researcher")[0][2][1]["content"]
    assert "Task 1 [To Do]: Initialize repo" in script.of("responder")[0][2][0]["content"]
    assert "libpcap" not in str(script.of("planner")[0][2])  # the planner writes web queries


# ---------- creating the project from a plan ----------


def plan_message(client, headers, db) -> tuple[int, int]:
    chat_id = client.post("/chats", headers=headers).json()["chat_id"]
    reply = Message(chat_id=chat_id, sender="assistant", text=PLAN + "\n\nWant to work on this as a project? Use the button below to create it with these tasks.")
    db.add(reply)
    db.flush()
    db.add(MessageExtra(message_id=reply.message_id, plan={
        "project_name": "Sniffer", "project_id": None, "tasks": [{"title": t, "description": d} for t, d in TASKS]}))
    db.commit()
    return chat_id, reply.message_id


def create(client, headers, chat_id, message_id, **extra):
    body = {"name": "Sniffer", "tasks": [{"title": t, "description": d} for t, d in TASKS], **extra}
    return client.post(f"/chats/{chat_id}/messages/{message_id}/project", json=body, headers=headers)


def test_the_plan_is_saved_as_a_pinned_note_and_the_chat_moves(client, alice, fake, db_session):
    chat_id, message_id = plan_message(client, alice, db_session)
    project_id = create(client, alice, chat_id, message_id).json()["project_id"]
    notes = client.get(f"/projects/{project_id}/notes", headers=alice).json()
    assert [(n["title"], n["pinned"], n["source_chat_id"]) for n in notes] == [("Project plan", True, chat_id)]
    assert notes[0]["content"].startswith("# Project plan:") and "Use the button below" not in notes[0]["content"]
    db_session.expire_all()
    assert db_session.get(Chat, chat_id).project_id == project_id
    assert chat_id not in [c["chat_id"] for c in client.get("/chats", headers=alice).json()]
    system = prompt_of(client, alice, chat_in(client, alice, project_id), fake, "what is task 3?")
    assert "Task 3 [To Do]: Build flow aggregation module" in system and "Python with Scapy and Rich." in system


def test_the_chat_can_stay_where_it_is(client, alice, db_session):
    chat_id, message_id = plan_message(client, alice, db_session)
    assert create(client, alice, chat_id, message_id, move_chat=False).status_code == 201
    db_session.expire_all()
    assert db_session.get(Chat, chat_id).project_id is None


def test_only_the_owner_can_create_and_move(client, alice, db_session):
    chat_id, message_id = plan_message(client, alice, db_session)
    bob = register_user(client, "context-bob@example.com")
    assert create(client, bob, chat_id, message_id).status_code == 404
    db_session.expire_all()
    assert db_session.get(Chat, chat_id).project_id is None
    assert db_session.scalars(select(ProjectNote).where(ProjectNote.source_chat_id == chat_id)).all() == []


def test_the_plan_note_can_be_edited_and_deleted_by_its_owner_only(client, alice, db_session):
    chat_id, message_id = plan_message(client, alice, db_session)
    project_id = create(client, alice, chat_id, message_id).json()["project_id"]
    url = f"/projects/{project_id}/notes/{client.get(f'/projects/{project_id}/notes', headers=alice).json()[0]['note_id']}"
    bob = register_user(client, "context-bob@example.com")
    assert client.patch(url, json={"content": "x"}, headers=bob).status_code == 404
    assert client.delete(url, headers=bob).status_code == 404
    assert client.patch(url, json={"content": "shorter"}, headers=alice).json()["content"] == "shorter"
    assert client.delete(url, headers=alice).status_code == 204


def test_deleting_the_source_chat_keeps_the_note(client, alice, db_session):
    chat_id, message_id = plan_message(client, alice, db_session)
    project_id = create(client, alice, chat_id, message_id, move_chat=False).json()["project_id"]
    assert client.delete(f"/chats/{chat_id}", headers=alice).status_code == 204
    db_session.expire_all()
    notes = client.get(f"/projects/{project_id}/notes", headers=alice).json()
    assert len(notes) == 1 and notes[0]["source_chat_id"] is None


# ---------- many facts: only the relevant ones (FR-6, FR-11) ----------


def new_row(db, email="facts@example.com") -> Project:
    user = User(name="F", email=email, password_hash="x")
    db.add(user)
    db.flush()
    project = Project(user_id=user.user_id, title="Bench", description="")
    db.add(project)
    db.commit()
    return project


def add_facts(db, project, texts):
    for text in texts:
        db.add(ProjectFact(project_id=project.project_id, kind="decision", text=text))
    db.commit()


def word_embeddings(monkeypatch):
    """Two directions only: about panels, or about anything else."""
    def vector(text):
        return [1.0, 0.0] + [0.0] * 766 if "panel" in text.lower() else [0.0, 1.0] + [0.0] * 766

    calls = []
    monkeypatch.setattr(project_context, "embed_chunks", lambda texts, s: calls.append(len(texts)) or [vector(t) for t in texts])
    monkeypatch.setattr(project_context, "embed_query", lambda text, s: vector(text))
    return calls


def test_up_to_twenty_facts_are_all_listed_without_embedding(db_session, monkeypatch, test_settings):
    calls = word_embeddings(monkeypatch)
    row = new_row(db_session)
    add_facts(db_session, row, [f"Fact number {n}" for n in range(20)])
    assert len(project_context.relevant_facts(db_session, row.project_id, "panel", test_settings)) == 20
    assert calls == []


def test_above_twenty_only_the_closest_are_listed(db_session, monkeypatch, test_settings):
    calls = word_embeddings(monkeypatch)
    row, other = new_row(db_session), new_row(db_session, "other@example.com")
    add_facts(db_session, row, ["The panel is 100 watts", "Panel angle is 30 degrees"] + [f"Fact {n}" for n in range(30)])
    add_facts(db_session, other, ["Another project's panel secret"])
    picked = project_context.relevant_facts(db_session, row.project_id, "Which panel?", test_settings)
    assert len(picked) == test_settings.project_facts_top_k
    assert {"The panel is 100 watts", "Panel angle is 30 degrees"} <= {f.text for f in picked[:2]}
    block = project_context.build(db_session, row, 0, test_settings, "Which panel?").system
    assert "100 watts" in block and "secret" not in block and len(block) <= test_settings.project_context_tokens * 4 + 200
    assert calls == [32]  # embedded once, then stored


def test_without_the_embedding_model_the_newest_are_used(db_session, monkeypatch, test_settings):
    def broken(*args):
        raise EmbeddingError("down")

    monkeypatch.setattr(project_context, "embed_chunks", broken)
    row = new_row(db_session)
    add_facts(db_session, row, [f"Fact {n}" for n in range(25)])
    picked = project_context.relevant_facts(db_session, row.project_id, "panel", test_settings)
    assert [f.text for f in picked][:2] == ["Fact 24", "Fact 23"] and len(picked) == 10
