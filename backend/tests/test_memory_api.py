"""/memories: list, add, edit, confirm, delete, history, restore, settings, and user isolation."""

from datetime import timedelta

import pytest

from app.models.memory import Memory
from tests.chat_helpers import register_user
from tests.memory_helpers import START, add_memory, embedder, fake_clock, near, unit, user_id_of  # noqa: F401

pytestmark = pytest.mark.integration


@pytest.fixture
def alice(client):
    headers = register_user(client, "alice-mem@example.com")
    return headers, user_id_of(client, headers)


@pytest.fixture
def bob(client):
    headers = register_user(client, "bob-mem@example.com")
    return headers, user_id_of(client, headers)


@pytest.fixture(autouse=True)
def _env(embedder, fake_clock):  # every test here uses the fake embedder and the fake clock
    pass


def test_new_users_have_memory_on(client, alice):
    headers, _ = alice
    assert client.get("/auth/me", headers=headers).json()["auto_memory"] is True
    assert client.get("/settings/memory", headers=headers).json() == {"memory_enabled": True}


def test_everything_needs_a_login(client):
    for method, url in [
        ("GET", "/memories"), ("POST", "/memories"), ("DELETE", "/memories"), ("GET", "/memories/conflicts"),
        ("GET", "/memories/recheck?chat_id=1"), ("PATCH", "/memories/1"), ("POST", "/memories/1/confirm"),
        ("DELETE", "/memories/1"), ("GET", "/memories/1/versions"), ("POST", "/memories/1/restore/1"),
        ("GET", "/settings/memory"), ("PATCH", "/settings/memory"),
    ]:
        assert client.request(method, url).status_code == 401, (method, url)


def test_add_by_hand_and_list(client, alice):
    headers, _ = alice
    response = client.post("/memories", json={"text": "The user lives in Lahore", "type": "slow", "category": "Identity"}, headers=headers)
    assert response.status_code == 201
    body = response.json()
    assert body["confidence"] == 1.0 and body["status"] == "active"
    assert body["category"] == "identity"
    assert body["source_chat_id"] is None and body["source_message_id"] is None  # added by hand
    assert body["days_until_check"] == pytest.approx(138.6, abs=0.1)
    assert [m["memory_id"] for m in client.get("/memories", headers=headers).json()] == [body["memory_id"]]


def test_confidence_falls_with_the_fake_clock(client, alice, fake_clock):
    headers, _ = alice
    client.post("/memories", json={"text": "The user is preparing for an exam", "type": "fast"}, headers=headers)
    fake_clock.advance(10)
    item = client.get("/memories", headers=headers).json()[0]
    assert item["confidence"] == pytest.approx(0.7408, abs=0.001)  # exp(-0.03 * 10)
    assert item["days_until_check"] == pytest.approx(13.1, abs=0.1)
    assert item["status"] == "active"


def test_list_filters(client, alice, db_session):
    headers, uid = alice
    add_memory(db_session, uid, "The user likes tea", "slow", unit(1), category="preference")
    add_memory(db_session, uid, "The user is called Sam", "stable", unit(2), category="identity")
    add_memory(db_session, uid, "The user has an exam", "fast", unit(3), status="archived", category="plan")

    def texts(query):
        return sorted(m["text"] for m in client.get("/memories" + query, headers=headers).json())

    assert len(texts("")) == 3
    assert texts("?type=stable") == ["The user is called Sam"]
    assert texts("?status=archived") == ["The user has an exam"]
    assert texts("?search=TEA") == ["The user likes tea"]
    assert texts("?search=identity") == ["The user is called Sam"]  # the category is searched too
    assert texts("?search=%25") == []  # a typed % is not a wildcard
    assert client.get("/memories?status=bogus", headers=headers).status_code == 422


def test_secrets_are_not_stored(client, alice):
    headers, _ = alice
    response = client.post("/memories", json={"text": "my password is hunter2"}, headers=headers)
    assert response.status_code == 422 and "password" in response.json()["detail"]
    assert client.get("/memories", headers=headers).json() == []


def test_the_same_text_twice_is_refused_and_the_cap_holds(client, alice, test_settings):
    headers, _ = alice
    assert client.post("/memories", json={"text": "The user likes tea"}, headers=headers).status_code == 201
    assert client.post("/memories", json={"text": "the user LIKES tea"}, headers=headers).status_code == 409
    test_settings.memory_max_per_user = 1
    assert client.post("/memories", json={"text": "The user likes coffee"}, headers=headers).status_code == 409


def test_edit_keeps_the_old_text_and_confirms(client, alice, fake_clock):
    headers, _ = alice
    created = client.post("/memories", json={"text": "The user lives in Lahore", "type": "fast"}, headers=headers).json()
    fake_clock.advance(30)  # below the threshold now
    assert client.get("/memories", headers=headers).json()[0]["status"] == "needs_check"
    edited = client.patch(f"/memories/{created['memory_id']}", json={"text": "The user lives in Karachi"}, headers=headers).json()
    assert edited["text"] == "The user lives in Karachi"
    assert edited["status"] == "active" and edited["confidence"] == 1.0
    history = client.get(f"/memories/{created['memory_id']}/versions", headers=headers).json()
    assert [(v["reason"], v["text"]) for v in history] == [
        ("edited", "The user lives in Karachi"),
        ("created", "The user lives in Lahore"),
    ]


def test_edit_type_and_category_only(client, alice):
    headers, _ = alice
    created = client.post("/memories", json={"text": "The user likes tea"}, headers=headers).json()
    edited = client.patch(f"/memories/{created['memory_id']}", json={"type": "stable", "category": "Taste"}, headers=headers).json()
    assert (edited["type"], edited["category"], edited["text"]) == ("stable", "taste", "The user likes tea")


def test_confirm_resets_the_clock(client, alice, fake_clock):
    headers, _ = alice
    created = client.post("/memories", json={"text": "The user has an exam", "type": "fast"}, headers=headers).json()
    fake_clock.advance(40)
    assert client.get("/memories", headers=headers).json()[0]["status"] == "needs_check"
    confirmed = client.post(f"/memories/{created['memory_id']}/confirm", headers=headers).json()
    assert confirmed["status"] == "active" and confirmed["confidence"] == 1.0
    assert confirmed["last_confirmed_at"] == fake_clock.value.isoformat().replace("+00:00", "Z")
    history = client.get(f"/memories/{created['memory_id']}/versions", headers=headers).json()
    assert history[0]["reason"] == "confirmed"


def test_archive_and_unarchive(client, alice, fake_clock):
    headers, _ = alice
    mid = client.post("/memories", json={"text": "The user likes tea"}, headers=headers).json()["memory_id"]
    archived = client.patch(f"/memories/{mid}", json={"status": "archived"}, headers=headers).json()
    assert archived["status"] == "archived" and archived["days_until_check"] is None
    assert client.post(f"/memories/{mid}/confirm", headers=headers).status_code == 409
    fake_clock.advance(500)  # time does not touch an archived memory
    assert client.get("/memories", headers=headers).json()[0]["status"] == "archived"
    assert client.patch(f"/memories/{mid}", json={"status": "active"}, headers=headers).json()["status"] in ("active", "needs_check")


def test_restore_an_old_version(client, alice):
    headers, _ = alice
    created = client.post("/memories", json={"text": "The user lives in Lahore"}, headers=headers).json()
    mid = created["memory_id"]
    client.patch(f"/memories/{mid}", json={"text": "The user lives in Karachi"}, headers=headers)
    first = client.get(f"/memories/{mid}/versions", headers=headers).json()[-1]
    restored = client.post(f"/memories/{mid}/restore/{first['version_id']}", headers=headers).json()
    assert restored["text"] == "The user lives in Lahore"
    reasons = [v["reason"] for v in client.get(f"/memories/{mid}/versions", headers=headers).json()]
    assert reasons == ["restored", "edited", "created"]  # nothing was lost
    assert client.post(f"/memories/{mid}/restore/999999", headers=headers).status_code == 404


def test_delete_one_and_delete_all(client, alice, db_session):
    headers, uid = alice
    a = client.post("/memories", json={"text": "The user likes tea"}, headers=headers).json()["memory_id"]
    client.post("/memories", json={"text": "The user likes coffee"}, headers=headers)
    assert client.delete(f"/memories/{a}", headers=headers).status_code == 204
    assert client.delete(f"/memories/{a}", headers=headers).status_code == 404
    assert len(client.get("/memories", headers=headers).json()) == 1
    assert client.request("DELETE", "/memories", json={"confirm": False}, headers=headers).status_code == 400
    assert client.request("DELETE", "/memories", json={}, headers=headers).status_code == 400
    assert len(client.get("/memories", headers=headers).json()) == 1
    assert client.request("DELETE", "/memories", json={"confirm": True}, headers=headers).json() == {"deleted": 1}
    assert client.get("/memories", headers=headers).json() == []
    assert db_session.query(Memory).filter_by(user_id=uid).count() == 0  # really removed


def test_switching_memory_off_keeps_the_memories_visible(client, alice):
    headers, _ = alice
    client.post("/memories", json={"text": "The user likes tea"}, headers=headers)
    assert client.patch("/settings/memory", json={"enabled": False}, headers=headers).json() == {"memory_enabled": False}
    assert client.get("/auth/me", headers=headers).json()["auto_memory"] is False
    assert len(client.get("/memories", headers=headers).json()) == 1
    assert client.patch("/settings/memory", json={"enabled": True}, headers=headers).json() == {"memory_enabled": True}


# ---------- one user can never see or touch another's memories ----------


def test_user_isolation_on_every_endpoint(client, alice, bob, db_session, fake_clock):
    a_headers, a_id = alice
    b_headers, b_id = bob
    secret = add_memory(db_session, a_id, "Alice's private fact", "slow", unit(1))
    other = add_memory(db_session, a_id, "Alice's other fact", "slow", unit(2))
    old = secret.memory_id
    version = client.get(f"/memories/{old}/versions", headers=a_headers).json()[0]["version_id"]

    assert client.get("/memories", headers=b_headers).json() == []
    assert client.get("/memories?search=Alice", headers=b_headers).json() == []
    for method, url, body in [
        ("PATCH", f"/memories/{old}", {"text": "hacked"}),
        ("POST", f"/memories/{old}/confirm", None),
        ("DELETE", f"/memories/{old}", None),
        ("GET", f"/memories/{old}/versions", None),
        ("POST", f"/memories/{old}/restore/{version}", None),
    ]:
        response = client.request(method, url, json=body, headers=b_headers)
        assert response.status_code == 404, (method, url, response.text)
    # a memory id of Bob's version list cannot reach Alice's version either
    mine = client.post("/memories", json={"text": "Bob's fact"}, headers=b_headers).json()["memory_id"]
    assert client.post(f"/memories/{mine}/restore/{version}", headers=b_headers).status_code == 404

    # Bob deleting everything leaves Alice's memories alone
    assert client.request("DELETE", "/memories", json={"confirm": True}, headers=b_headers).json() == {"deleted": 1}
    db_session.expire_all()
    memory = db_session.get(Memory, old)
    assert memory.text == "Alice's private fact" and memory.status == "active"
    assert db_session.get(Memory, other.memory_id) is not None
    assert len(client.get("/memories", headers=a_headers).json()) == 2
