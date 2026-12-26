"""The routing and cost log (SRS FR-23): ownership, filters, the saving maths and the CSV.
Real database, every test rolled back. The rows are made by hand, so the numbers are exact."""

import csv
import io
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.models.agent import AgentRun, AgentStep
from app.models.chat import Chat, Message, Subtask
from app.models.project import Project
from app.models.user import User
from app.models.web import WebSearch
from app.routing import log, pricing
from tests.chat_helpers import chat_settings, register_user

pytestmark = pytest.mark.integration

SMALL = "openai/gpt-oss-20b"
BIG = "nvidia/nemotron-3-ultra-550b-a55b:free"
WHEN = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)


@pytest.fixture
def test_settings():
    return chat_settings()


@pytest.fixture(autouse=True)
def fake_prices(monkeypatch):
    """Round numbers: $1 / $2 per million on the small model, $10 / $20 on the strong one."""
    monkeypatch.setitem(pricing.PRICES, SMALL, pricing.Price(1.0, 2.0, free=True))
    monkeypatch.setitem(pricing.PRICES, BIG, pricing.Price(10.0, 20.0, free=True))


def user_id(db, email):
    return db.scalar(select(User.user_id).where(User.email == email))


def make_chat(db, owner, title="Chat", project_id=None):
    chat = Chat(user_id=owner, title=title, project_id=project_id)
    db.add(chat)
    db.flush()
    return chat.chat_id


def add_reply(db, chat_id, *, tier="small_cloud", model=SMALL, complexity="Medium", tokens=(1000, 500),
              cost=0.002, when=WHEN, seconds=2.0, note=None, text="An answer", question="A question"):
    db.add(Message(chat_id=chat_id, sender="user", text=question))
    reply = Message(chat_id=chat_id, sender="assistant", text=text, model_used=model)
    db.add(reply)
    db.flush()
    db.add(Subtask(
        message_id=reply.message_id, kind="reply", description=question, complexity=complexity, tier=tier,
        model_used=model, response_time=seconds, cost=cost, note=note, created_at=when,
        tokens_in=tokens[0] if tokens else None, tokens_out=tokens[1] if tokens else None,
    ))
    db.flush()
    return reply.message_id


def add_task(db, owner, chat_id, message_id=None):
    run = AgentRun(user_id=owner, chat_id=chat_id, title="Task", status="done", message_id=message_id)
    db.add(run)
    db.flush()
    common = dict(run_id=run.run_id, complexity="High", started_at=WHEN, status="success")
    db.add(AgentStep(position=1, agent="planner", subtask="Plan", tier="small_cloud", model=SMALL,
                     seconds=1.0, tokens_in=100, tokens_out=100, cost=0.0003, **common))
    db.add(AgentStep(position=2, agent="web_search", subtask="Search", model="Tavily", seconds=1.0, **common))
    db.add(WebSearch(user_id=owner, chat_id=chat_id, run_id=run.run_id, query_length=10, result_count=3,
                     credits=1, seconds=4.0, status="ok", created_at=WHEN))
    db.flush()


@pytest.fixture
def alice(client, db_session):
    headers = register_user(client, "alice-log@example.com")
    return headers, user_id(db_session, "alice-log@example.com")


@pytest.fixture
def bob(client, db_session):
    headers = register_user(client, "bob-log@example.com")
    return headers, user_id(db_session, "bob-log@example.com")


def get(client, headers, path="/routing/log", **params):
    return client.get(path, params=params, headers=headers)


def test_needs_a_login(client):
    for path in ("/routing/log", "/routing/summary", "/routing/models", "/routing/log.csv"):
        assert client.get(path).status_code == 401


def test_an_empty_log(client, alice):
    headers, _ = alice
    assert get(client, headers).json() == {"total": 0, "limit": 25, "offset": 0, "items": []}
    summary = get(client, headers, "/routing/summary").json()
    assert summary["calls"] == 0 and summary["total_cost"] == 0
    assert summary["average_seconds"] is None and summary["saving_percent"] is None


def test_the_three_sources_and_web_steps_are_not_counted_twice(client, db_session, alice):
    headers, owner = alice
    chat = make_chat(db_session, owner)
    add_reply(db_session, chat)
    add_task(db_session, owner, chat)
    db_session.commit()
    items = get(client, headers).json()["items"]
    assert sorted(i["source"] for i in items) == ["reply", "task_step", "web_search"]
    search = next(i for i in items if i["source"] == "web_search")
    assert search["credits"] == 1 and search["cost"] == 0 and search["seconds"] == 4.0
    assert search["baseline_cost"] is None and search["complexity"] is None


def test_the_saving_uses_the_strongest_model_and_real_tokens(client, db_session, alice):
    headers, owner = alice
    chat = make_chat(db_session, owner)
    add_reply(db_session, chat, tokens=(1000, 500), cost=0.002)  # strong: 0.01 + 0.01 = 0.02
    add_reply(db_session, chat, tier="local", model="llama-test", complexity="Low", tokens=(1000, 500), cost=0.0)
    add_reply(db_session, chat, tier="strong_cloud", model=BIG, complexity="High", tokens=(1000, 500), cost=0.02)
    db_session.commit()
    s = get(client, headers, "/routing/summary").json()
    assert s["strongest_model"] == BIG
    assert s["baseline_cost"] == pytest.approx(0.06)
    assert s["total_cost"] == pytest.approx(0.022)
    assert s["saving"] == pytest.approx(0.038)
    assert s["saving_percent"] == pytest.approx(63.3)
    assert s["estimated_rows"] == 0 and s["average_seconds"] == 2.0
    assert {b["key"]: b["calls"] for b in s["by_complexity"]} == {"Low": 1, "Medium": 1, "High": 1}
    assert s["by_model"][0]["key"] == BIG
    assert s["per_day"] == [{"key": "2026-12-10", "calls": 3, "cost": pytest.approx(0.022)}]


def test_web_searches_cost_the_configured_price(client, db_session, alice, test_settings):
    headers, owner = alice
    add_task(db_session, owner, make_chat(db_session, owner))
    db_session.commit()
    test_settings.web_search_price_per_credit = 0.008
    items = get(client, headers, source="web_search").json()["items"]
    assert items[0]["cost"] == pytest.approx(0.008)


def test_missing_tokens_are_estimated_from_the_text_and_labelled(client, db_session, alice):
    headers, owner = alice
    chat = make_chat(db_session, owner)
    add_reply(db_session, chat, tokens=None, cost=None, question="q" * 400, text="a" * 800)
    db_session.commit()
    row = get(client, headers).json()["items"][0]
    assert row["estimated"] is True
    assert (row["tokens_in"], row["tokens_out"]) == (100, 200)
    assert row["cost"] == pytest.approx((100 * 1 + 200 * 2) / 1e6)
    assert row["baseline_cost"] == pytest.approx((100 * 10 + 200 * 20) / 1e6)


def test_without_openrouter_the_strongest_is_groq(test_settings):
    groq_only = test_settings.model_copy(update={"openrouter_model": ""})
    assert log.strongest(groq_only)[0] == SMALL


def test_only_your_own_rows(client, db_session, alice, bob):
    headers, owner = alice
    other_headers, other = bob
    chat = make_chat(db_session, owner)
    add_reply(db_session, chat)
    add_task(db_session, owner, chat)
    project = Project(user_id=owner, title="Mine")
    db_session.add(project)
    db_session.commit()
    assert get(client, other_headers).json()["total"] == 0
    assert get(client, other_headers, "/routing/models").json() == []
    assert len(get(client, other_headers, "/routing/log.csv").text.splitlines()) == 1
    assert get(client, other_headers, chat_id=chat).status_code == 404
    assert get(client, other_headers, "/routing/summary", project_id=project.project_id).status_code == 404
    assert get(client, other_headers, "/routing/log.csv", chat_id=chat).status_code == 404


def test_filters(client, db_session, alice):
    headers, owner = alice
    project = Project(user_id=owner, title="P")
    db_session.add(project)
    db_session.flush()
    plain = make_chat(db_session, owner, "Plain")
    inside = make_chat(db_session, owner, "Inside", project.project_id)
    add_reply(db_session, plain, when=WHEN - timedelta(days=5), complexity="Low")
    add_reply(db_session, inside, model=BIG, tier="strong_cloud", complexity="High")
    db_session.commit()

    def total(**params):
        return get(client, headers, **params).json()["total"]

    assert total() == 2
    assert total(chat_id=plain) == 1
    assert total(project_id=project.project_id) == 1
    assert total(complexity="High") == 1
    assert total(model=SMALL) == 1
    assert total(source="task_step") == 0
    assert total(**{"from": "2026-12-10"}) == 1
    assert total(to="2026-12-05") == 1
    assert total(**{"from": "2026-12-05", "to": "2026-12-10"}) == 2
    # 12:00 UTC is already the next day 13 hours east of UTC
    assert total(**{"from": "2026-12-11", "tz_offset": -780}) == 1
    assert get(client, headers, "/routing/models").json() == sorted([SMALL, BIG])


def test_sorting_and_paging(client, db_session, alice):
    headers, owner = alice
    chat = make_chat(db_session, owner)
    for n in range(30):
        add_reply(db_session, chat, cost=n / 1000, seconds=30 - n, when=WHEN + timedelta(minutes=n))
    db_session.commit()
    first = get(client, headers).json()
    assert first["total"] == 30 and len(first["items"]) == 25
    assert len(get(client, headers, offset=25).json()["items"]) == 5
    assert get(client, headers, sort="cost", order="asc").json()["items"][0]["cost"] == 0
    assert get(client, headers, sort="duration", order="desc").json()["items"][0]["seconds"] == 30
    assert get(client, headers, sort="name").status_code == 422
    assert get(client, headers, limit=1000).status_code == 422


def test_fallback_is_flagged(client, db_session, alice):
    headers, owner = alice
    add_reply(db_session, make_chat(db_session, owner),
              note="Planned local, answered by small_cloud. Unavailable: local: off")
    db_session.commit()
    assert get(client, headers).json()["items"][0]["fallback"] is True


@pytest.mark.parametrize("text", ["=1+1", "+cmd", "-2", "@sum(a1)", "  =x", "\tfoo"])
def test_cells_a_spreadsheet_would_run_are_escaped(text):
    assert log.safe_cell(text) == "'" + text


def test_numbers_and_ordinary_text_are_not_escaped():
    assert log.safe_cell(-2) == "-2" and log.safe_cell("hello = 1") == "hello = 1" and log.safe_cell(None) == ""


def test_the_csv(client, db_session, alice):
    headers, owner = alice
    add_reply(db_session, make_chat(db_session, owner, "=HYPERLINK(1)"), question="@evil, with a comma")
    db_session.commit()
    response = get(client, headers, "/routing/log.csv")
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment" in response.headers["content-disposition"]
    header, row = list(csv.reader(io.StringIO(response.text)))
    cells = dict(zip(header, row, strict=True))
    assert cells["chat_title"] == "'=HYPERLINK(1)" and cells["description"] == "'@evil, with a comma"


def test_a_real_reply_stores_its_tokens(client, db_session, alice, models):  # noqa: F811
    from app.routing.types import Tier
    from tests.chat_helpers import LOW, FakeChat, send

    headers, _ = alice
    models[Tier.LOCAL] = FakeChat()
    chat = client.post("/chats", headers=headers).json()["chat_id"]
    send(client, headers, chat, LOW)
    row = db_session.scalar(select(Subtask).where(Subtask.kind == "reply").order_by(Subtask.subtask_id.desc()))
    assert (row.tokens_in, row.tokens_out, row.tokens_estimated) == (12, 34, False)


from tests.chat_helpers import models  # noqa: E402, F401  (a fixture)
