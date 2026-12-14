"""The list for a long memory page: pages, sorting, category counts, one memory, and several at once."""

from datetime import timedelta
from types import SimpleNamespace

import pytest

from tests.chat_helpers import register_user
from tests.memory_helpers import add_memory, fake_clock, unit, user_id_of  # noqa: F401

pytestmark = pytest.mark.integration


@pytest.fixture
def alice(client):
    headers = register_user(client, "alice-page@example.com")
    return SimpleNamespace(headers=headers, id=user_id_of(client, headers))


@pytest.fixture
def sixty(db_session, alice, fake_clock):
    """60 memories, one per day, oldest first; 20 in each of three categories."""
    made = []
    for n in range(60):
        when = fake_clock.value + timedelta(days=n)
        made.append(
            add_memory(db_session, alice.id, f"The user fact {n:02d}", "slow", unit(1), confirmed=when, category=["goal", "home", "work"][n % 3])
        )
    fake_clock.advance(60)
    return made


def texts(client, alice, **params):
    response = client.get("/memories", params=params, headers=alice.headers)
    assert response.status_code == 200
    return [m["text"] for m in response.json()]


def test_pages_of_25(client, alice, sixty):
    first = texts(client, alice, limit=25, sort="newest")
    second = texts(client, alice, limit=25, offset=25, sort="newest")
    third = texts(client, alice, limit=25, offset=50, sort="newest")
    assert (len(first), len(second), len(third)) == (25, 25, 10)
    assert first[0] == "The user fact 59" and third[-1] == "The user fact 00"
    assert len(set(first + second + third)) == 60
    assert len(texts(client, alice)) == 60  # without a limit: everything, as before


def test_sorting(client, alice, sixty, db_session):
    assert texts(client, alice, sort="oldest", limit=2) == ["The user fact 00", "The user fact 01"]
    # a short-term memory confirmed recently needs attention sooner than a medium one confirmed long ago
    add_memory(db_session, alice.id, "The user exam is soon", "fast", unit(2), confirmed=sixty[-1].last_confirmed_at)
    assert texts(client, alice, sort="attention", limit=2) == ["The user exam is soon", "The user fact 00"]


def test_categories_count_under_the_same_filters(client, alice, sixty):
    def counts(**params):
        return {c["category"]: c["count"] for c in client.get("/memories/categories", params=params, headers=alice.headers).json()}

    assert counts(status="active") == {"goal": 20, "home": 20, "work": 20}
    assert counts(search="fact 0") == {"goal": 4, "home": 3, "work": 3}
    assert counts(status="archived") == {}
    assert len(texts(client, alice, category="home", limit=25)) == 20
    assert texts(client, alice, category="home", search="fact 01") == ["The user fact 01"]


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 201}, {"offset": -1}, {"sort": "random"}])
def test_bad_paging_values_are_refused(client, alice, params):
    assert client.get("/memories", params=params, headers=alice.headers).status_code == 422


def test_one_memory_and_only_mine(client, alice, sixty):
    memory_id = sixty[0].memory_id
    assert client.get(f"/memories/{memory_id}", headers=alice.headers).json()["text"] == "The user fact 00"
    other = register_user(client, "bob-page@example.com")
    assert client.get(f"/memories/{memory_id}", headers=other).status_code == 404


def test_several_at_once_touch_only_my_memories(client, alice, sixty):
    ids = [m.memory_id for m in sixty[:5]]
    other = register_user(client, "bob-bulk@example.com")

    def bulk(headers, action, chosen):
        return client.post("/memories/bulk", json={"ids": chosen, "action": action}, headers=headers)

    assert bulk(other, "delete", ids).json() == {"done": 0}
    assert bulk(alice.headers, "archive", ids[:3]).json() == {"done": 3}
    assert len(texts(client, alice, status="archived")) == 3
    assert bulk(alice.headers, "delete", ids).json() == {"done": 5}
    assert len(texts(client, alice)) == 55
    assert bulk(alice.headers, "delete", []).status_code == 422
    assert bulk(alice.headers, "forget", ids).status_code == 422
