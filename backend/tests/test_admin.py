"""Administration (FR-25, FR-26, BR-25, BR-26): roles from the database, deactivate and reactivate,
reset links, what an admin can NOT read, monitoring, the /dev switch and the command line.
Real database, every test rolled back; Redis, the worker and Ollama are replaced."""

from contextlib import nullcontext
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select, update

from app import cli
from app.admin import monitoring, service
from app.core import clock
from app.main import app
from app.models.admin import AdminAction, ErrorEvent, JobRun, PasswordResetToken
from app.models.chat import Chat, Message
from app.models.memory import Memory
from app.models.project import Project
from app.models.user import User
from app.workers import monitoring as signals
from tests.account_helpers import populate_user
from tests.chat_helpers import chat_settings, register_user
from tests.memory_helpers import fake_clock  # noqa: F401  (a fixture)

pytestmark = pytest.mark.integration

PASSWORD = "test-password"


@pytest.fixture
def test_settings():
    return chat_settings()


@pytest.fixture(autouse=True)
def only_this_test(request):
    """`uv run pytest` uses the database in .env, which may hold real accounts and job rows. Inside
    the transaction that is rolled back, existing administrators become users and the admin and
    monitoring tables start empty. Nothing of this stays."""
    if "db_session" not in request.fixturenames:
        return
    db = request.getfixturevalue("db_session")
    db.execute(update(User).where(User.role == "Administrator").values(role="User"))
    for model in (JobRun, ErrorEvent, AdminAction, PasswordResetToken):
        db.execute(delete(model))
    db.commit()


def find(db, email) -> User:
    return db.scalar(select(User).where(User.email == email))


@pytest.fixture
def admin(client, db_session):
    headers = register_user(client, "boss@example.com", "Boss")
    find(db_session, "boss@example.com").role = "Administrator"
    db_session.commit()
    return headers


@pytest.fixture
def user(client):
    return register_user(client, "worker@example.com", "Worker")


def uid(db, email="worker@example.com") -> int:
    return find(db, email).user_id


ADMIN_CALLS = [
    ("get", "/admin/users"), ("get", "/admin/system"), ("get", "/admin/actions"),
    ("post", "/admin/users/1/deactivate"), ("post", "/admin/users/1/reactivate"), ("post", "/admin/users/1/reset-link"),
]


@pytest.mark.parametrize("method,path", ADMIN_CALLS)
def test_admin_endpoints_need_an_administrator(client, user, method, path):
    assert getattr(client, method)(path).status_code == 401
    assert getattr(client, method)(path, headers=user).status_code == 403


def test_the_role_is_read_from_the_database_on_every_request(client, db_session, user):
    assert client.get("/admin/users", headers=user).status_code == 403
    find(db_session, "worker@example.com").role = "Administrator"
    db_session.commit()
    assert client.get("/admin/users", headers=user).status_code == 200  # the same token
    find(db_session, "worker@example.com").role = "User"
    db_session.commit()
    assert client.get("/admin/users", headers=user).status_code == 403


def test_the_user_list_has_counts_only(client, db_session, admin, user):
    populate_user(db_session, uid(db_session))
    page = client.get("/admin/users", params={"q": "work"}, headers=admin).json()
    assert page["total"] == 1
    row = page["items"][0]
    assert set(row) == {"user_id", "name", "email", "role", "status", "created_at", "last_login_at",
                        "chats", "documents", "memories", "projects"}
    assert (row["chats"], row["documents"], row["memories"], row["projects"]) == (1, 1, 1, 1)
    assert row["last_login_at"] is not None


def test_search_and_paging(client, db_session, admin, user):
    everyone = db_session.scalar(select(func.count()).select_from(User))
    assert client.get("/admin/users", params={"limit": 1}, headers=admin).json()["total"] == everyone
    assert len(client.get("/admin/users", params={"limit": 1, "offset": 1}, headers=admin).json()["items"]) == 1
    assert client.get("/admin/users", params={"q": "%"}, headers=admin).json()["total"] == 0


def test_deactivate_and_reactivate(client, db_session, admin, user):
    target = uid(db_session)
    assert client.post(f"/admin/users/{target}/deactivate", headers=admin).json()["status"] == "Deactivated"
    assert client.get("/auth/me", headers=user).status_code == 401  # at once
    login = {"email": "worker@example.com", "password": PASSWORD}
    assert client.post("/auth/login", json=login).status_code == 401
    assert client.post(f"/admin/users/{target}/reactivate", headers=admin).json()["status"] == "Active"
    assert client.get("/auth/me", headers=user).status_code == 401  # the old token stays dead
    assert client.post("/auth/login", json=login).status_code == 200
    actions = client.get("/admin/actions", headers=admin).json()
    assert [(a["admin"], a["action"], a["target"]) for a in actions] == [
        ("boss@example.com", "reactivate", "worker@example.com"),
        ("boss@example.com", "deactivate", "worker@example.com"),
    ]


def test_an_admin_cannot_deactivate_themselves(client, db_session, admin):
    response = client.post(f"/admin/users/{uid(db_session, 'boss@example.com')}/deactivate", headers=admin)
    assert response.status_code == 409
    assert find(db_session, "boss@example.com").status == "Active"


def test_the_last_active_admin_stays(client, db_session, admin):
    boss = uid(db_session, "boss@example.com")
    for action in (lambda: service.deactivate(db_session, None, boss),
                   lambda: service.set_role(db_session, None, boss, "User")):
        with pytest.raises(service.AdminError) as error:
            action()
        assert error.value.kind == "last_admin"
    # deleting the account is the third way round, and it is closed too
    response = client.request("DELETE", "/account", json={"password": PASSWORD, "confirm": "DELETE"}, headers=admin)
    assert response.status_code == 409
    assert find(db_session, "boss@example.com") is not None


def test_with_two_admins_one_can_go(client, db_session, admin, user):
    service.set_role(db_session, None, uid(db_session), "Administrator")
    assert client.post(f"/admin/users/{uid(db_session)}/deactivate", headers=admin).status_code == 200


# ---------- reset links ----------


def make_link(client, db, admin):
    response = client.post(f"/admin/users/{uid(db)}/reset-link", headers=admin)
    assert response.status_code == 200, response.text
    body = response.json()
    return body, body["link"].split("#token=")[1]


def reset(client, token, password="a-new-password"):
    return client.post("/auth/reset-password", json={"token": token, "new_password": password})


def test_a_reset_link_works_once_and_ends_every_session(client, db_session, admin, user):
    find(db_session, "worker@example.com").failed_attempts = 4
    db_session.commit()
    body, token = make_link(client, db_session, admin)
    assert body["emailed"] is False and body["link"].startswith("http://localhost:3000/reset-password#token=")
    stored = db_session.scalar(select(PasswordResetToken))
    assert stored.token_hash != token and len(stored.token_hash) == 64
    assert reset(client, token).status_code == 204
    assert client.get("/auth/me", headers=user).status_code == 401
    assert client.post("/auth/login", json={"email": "worker@example.com", "password": "a-new-password"}).status_code == 200
    db_session.expire_all()
    assert find(db_session, "worker@example.com").failed_attempts == 0
    assert reset(client, token, "yet-another-password").status_code == 400


def test_a_reset_link_expires_after_an_hour(client, db_session, admin, user, fake_clock):  # noqa: F811
    _, token = make_link(client, db_session, admin)
    fake_clock.advance(days=61 / 1440)
    assert reset(client, token).status_code == 400


def test_a_short_password_does_not_use_up_the_link(client, db_session, admin, user):
    _, token = make_link(client, db_session, admin)
    assert reset(client, token, "short").status_code == 422
    assert reset(client, token).status_code == 204


def test_a_new_link_cancels_the_old_one_and_an_inactive_account_gets_none(client, db_session, admin, user):
    _, first = make_link(client, db_session, admin)
    _, second = make_link(client, db_session, admin)
    assert reset(client, first).status_code == 400
    client.post(f"/admin/users/{uid(db_session)}/deactivate", headers=admin)
    assert reset(client, second).status_code == 400
    assert client.post(f"/admin/users/{uid(db_session)}/reset-link", headers=admin).status_code == 409


def test_the_link_is_emailed_only_when_smtp_is_set_up(client, db_session, admin, user, test_settings, monkeypatch):
    sent = []

    class FakeSMTP:
        def __init__(self, *args, **kwargs): pass
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def starttls(self): pass
        def login(self, *args): pass
        def send_message(self, message): sent.append(message)

    monkeypatch.setattr(service.smtplib, "SMTP", FakeSMTP)
    make_link(client, db_session, admin)
    assert sent == []
    test_settings.smtp_host, test_settings.smtp_from = "mail.invalid", "no-reply@example.com"
    body, _ = make_link(client, db_session, admin)
    assert body["emailed"] is True and sent[0]["To"] == "worker@example.com"


# ---------- an admin cannot read a user's data (BR-25) ----------


def test_an_admin_token_is_just_another_user_on_private_data(client, db_session, admin, user):
    owner = uid(db_session)
    chat = Chat(user_id=owner, title="Private")
    project = Project(user_id=owner, title="Secret project")
    db_session.add_all([chat, project])
    db_session.flush()
    db_session.add(Message(chat_id=chat.chat_id, sender="user", text="my private words"))
    now = clock.now()
    memory = Memory(user_id=owner, text="private fact", type="stable", category="x", last_confirmed_at=now,
                    created_at=now, updated_at=now, embedding=[0.1] * 768)
    db_session.add(memory)
    db_session.commit()
    for path in (f"/chats/{chat.chat_id}", f"/projects/{project.project_id}", f"/projects/{project.project_id}/tasks",
                 f"/projects/{project.project_id}/notes", f"/projects/{project.project_id}/tracking",
                 f"/memories/{memory.memory_id}/versions", f"/routing/log?chat_id={chat.chat_id}",
                 f"/routing/log?project_id={project.project_id}"):
        assert client.get(path, headers=admin).status_code == 404, path
    for path in ("/chats?scope=all", "/projects", "/documents", "/routing/models"):
        assert client.get(path, headers=admin).json() == [], path
    for path in ("/admin/users", "/admin/system", "/admin/actions"):
        text = client.get(path, headers=admin).text
        assert "private" not in text.lower() and "Secret project" not in text, path


# ---------- monitoring ----------


@pytest.fixture
def recorder(db_session, no_job_log, monkeypatch):
    factory = lambda: nullcontext(db_session)  # noqa: E731
    monkeypatch.setattr(signals, "get_session_factory", lambda: factory)
    return factory


def test_celery_signals_record_jobs_and_failures_without_any_content(db_session, recorder):
    task = SimpleNamespace(name="documents.index")
    signals.started(task_id="a", task=task)
    signals.finished(task_id="a", state="SUCCESS")
    signals.started(task_id="b", task=task)
    signals.failed(task_id="b", exception=ValueError("the user's secret text"), sender=task)
    signals.finished(task_id="b", state="FAILURE")
    jobs = list(db_session.scalars(select(JobRun).order_by(JobRun.job_id)))
    assert [(j.task_id, j.status, j.error) for j in jobs] == [("a", "success", None), ("b", "failed", "ValueError")]
    assert jobs[0].seconds is not None
    event = db_session.scalar(select(ErrorEvent))
    assert (event.source, event.location, event.message) == ("task", "documents.index", "ValueError")


def test_the_error_list_is_capped(db_session, recorder, monkeypatch):
    monkeypatch.setattr(monitoring, "KEEP_ERRORS", 3)
    for n in range(6):
        monitoring.record_error(recorder, "api", f"route {n}", RuntimeError("x"))
    assert list(db_session.scalars(select(ErrorEvent.location).order_by(ErrorEvent.event_id))) == ["route 3", "route 4", "route 5"]


def test_an_unhandled_api_error_is_recorded(client, db_session):
    def broken():
        raise KeyError("password=hunter2")

    app.add_api_route("/_test_broken/{n}", broken)
    try:
        response = TestClient(app, raise_server_exceptions=False).get("/_test_broken/42?secret=1")
        assert response.status_code == 500
    finally:
        app.router.routes.pop()
    event = db_session.scalar(select(ErrorEvent))
    assert (event.location, event.message) == ("GET /_test_broken/{n}", "KeyError")


def test_the_system_page(client, db_session, admin, recorder, monkeypatch, tmp_path, test_settings):
    test_settings.upload_dir = tmp_path / "uploads"
    monkeypatch.setattr(monitoring, "redis_queue_length", lambda settings: 2)
    monkeypatch.setattr(monitoring, "worker_online", lambda: True)
    monkeypatch.setattr(monitoring, "ollama_models", lambda settings: ["nomic-embed-text:latest"])
    calls_before = client.get("/admin/system", headers=admin).json()["calls_today"]
    signals.started(task_id="a", task=SimpleNamespace(name="memory.extract"))
    response = client.get("/admin/system", headers=admin)
    body = response.json()
    assert body["worker_online"] and body["queue_length"] == 2 and body["database"] and body["redis"]
    assert body["ollama_models"] == ["nomic-embed-text:latest"]
    assert body["groq_configured"] and body["openrouter_configured"] and body["tavily_configured"] is False
    assert body["job_counts"] == {"running": 1} and body["disk_free_bytes"] > 0 and body["calls_today"] == calls_before
    assert "groq-key" not in response.text and "or-key" not in response.text


def test_the_system_page_when_redis_is_down(client, admin, monkeypatch):
    monkeypatch.setattr(monitoring, "redis_queue_length", lambda settings: None)
    monkeypatch.setattr(monitoring, "worker_online", lambda: pytest.fail("must not ping without Redis"))
    monkeypatch.setattr(monitoring, "ollama_models", lambda settings: None)
    body = client.get("/admin/system", headers=admin).json()
    assert (body["redis"], body["worker_online"], body["ollama"], body["queue_length"]) == (False, False, False, None)


# ---------- the /dev switch ----------


def test_dev_endpoints_are_not_there_by_default(client, admin):
    for headers in ({}, admin):
        assert client.post("/dev/classify", json={"message": "hi"}, headers=headers).status_code == 404
        assert client.post("/dev/search", json={"query": "hi"}, headers=headers).status_code == 404


def test_switched_on_they_need_an_administrator(client, admin, user, test_settings):
    test_settings.dev_endpoints_enabled = True
    ask = lambda headers: client.post("/dev/classify", json={"message": "hi"}, headers=headers).status_code  # noqa: E731
    assert (ask({}), ask(user), ask(admin)) == (401, 403, 200)


# ---------- the command line ----------


def run_cli(db, argv, answers, passwords=()):
    database = db.get_bind().engine.url.database
    replies = iter([database if a == "<db>" else a for a in answers])
    secret = iter(passwords)
    return cli.main(argv, ask=lambda _: next(replies), ask_password=lambda _: next(secret),
                    session_factory=lambda: nullcontext(db))


def test_create_the_first_admin(db_session, capsys):
    code = run_cli(db_session, ["create-admin"], ["<db>", "First Admin", "first@example.com"], ["long-password"] * 2)
    assert code == 0
    assert find(db_session, "first@example.com").role == "Administrator"
    assert "long-password" not in capsys.readouterr().out
    assert db_session.scalar(select(AdminAction.admin_id)) is None


@pytest.mark.parametrize("argv,answers,passwords", [
    (["create-admin"], ["wrong-name"], []),
    (["create-admin", "--database", "somewhere_else"], [], []),
    (["create-admin"], ["<db>", "A", "a@example.com"], ["long-password", "different-one"]),
    (["create-admin"], ["<db>", "A", "a@example.com"], ["short", "short"]),
    (["create-admin"], ["<db>", "A", "not-an-email"], ["long-password"] * 2),
    (["promote-admin", "--email", "nobody@example.com"], ["<db>"], []),
])
def test_the_command_line_refuses(db_session, argv, answers, passwords):
    before = db_session.scalar(select(func.count()).select_from(User))
    assert run_cli(db_session, argv, answers, passwords) == 1
    assert db_session.scalar(select(func.count()).select_from(User)) == before


def test_promote_and_demote(client, db_session, user):
    assert run_cli(db_session, ["promote-admin", "--email", "Worker@Example.com"], ["<db>", "no"]) == 1
    assert run_cli(db_session, ["promote-admin", "--email", "Worker@Example.com"], ["<db>", "yes"]) == 0
    assert client.get("/admin/users", headers=user).status_code == 200
    assert run_cli(db_session, ["demote-admin", "--email", "worker@example.com"], ["<db>", "yes"]) == 1  # the only one


def test_a_reset_token_dies_with_its_account(client, db_session, admin, user):
    make_link(client, db_session, admin)
    db_session.delete(find(db_session, "worker@example.com"))
    db_session.commit()
    assert db_session.scalar(select(func.count()).select_from(PasswordResetToken)) == 0
    assert client.get("/admin/actions", headers=admin).json()[0]["target"].startswith("deleted account #")


