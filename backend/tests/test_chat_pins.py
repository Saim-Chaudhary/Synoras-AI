"""Pinned chats: pinning, order and privacy."""

import pytest

from tests.chat_helpers import register_user

pytestmark = pytest.mark.integration


@pytest.fixture
def alice(client):
    return register_user(client, "alice-pin@example.com", "Alice")


def make(client, headers, title: str) -> int:
    return client.post("/chats", json={"title": title}, headers=headers).json()["chat_id"]


def titles(client, headers, query: str = "") -> list[str]:
    return [c["title"] for c in client.get(f"/chats{query}", headers=headers).json()]


def test_a_pinned_chat_is_listed_first_and_pinning_does_not_count_as_activity(client, alice):
    old = make(client, alice, "older")
    make(client, alice, "newer")
    before = client.get(f"/chats/{old}", headers=alice).json()
    assert titles(client, alice) == ["newer", "older"] and before["pinned"] is False

    pinned = client.patch(f"/chats/{old}", json={"pinned": True}, headers=alice)

    assert pinned.status_code == 200 and pinned.json()["pinned"] is True
    assert pinned.json()["title"] == "older" and pinned.json()["updated_at"] == before["updated_at"]
    assert titles(client, alice) == ["older", "newer"]
    assert titles(client, alice, "?q=e") == ["older", "newer"]  # also in search results
    assert client.get(f"/chats/{old}", headers=alice).json()["pinned"] is True

    client.patch(f"/chats/{old}", json={"pinned": False}, headers=alice)
    assert titles(client, alice) == ["newer", "older"]


def test_renaming_keeps_the_pin_and_an_empty_change_is_refused(client, alice):
    chat_id = make(client, alice, "a")
    client.patch(f"/chats/{chat_id}", json={"pinned": True}, headers=alice)
    renamed = client.patch(f"/chats/{chat_id}", json={"title": "b"}, headers=alice).json()
    assert (renamed["title"], renamed["pinned"]) == ("b", True)
    assert client.patch(f"/chats/{chat_id}", json={}, headers=alice).status_code == 422


def test_only_the_owner_can_pin(client, alice):
    chat_id = make(client, alice, "mine")
    bob = register_user(client, "bob-pin@example.com", "Bob")
    assert client.patch(f"/chats/{chat_id}", json={"pinned": True}, headers=bob).status_code == 404
    assert client.get(f"/chats/{chat_id}", headers=alice).json()["pinned"] is False
