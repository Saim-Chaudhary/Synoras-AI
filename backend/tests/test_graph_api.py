"""GET /graph for the graph panel: shape, limit and privacy."""

import pytest

from tests.chat_helpers import register_user
from tests.test_retrieval import make_graph, person

pytestmark = pytest.mark.integration


def test_the_graph_has_nodes_edges_and_source_documents(client, db_session):
    headers, user_id = person(client, "alice-panel@example.com")
    make_graph(db_session, user_id)

    body = client.get("/graph", headers=headers).json()

    assert body["total_entities"] == 3
    assert body["entities"][0]["name"] == "Lab"  # the most connected first
    assert {e["name"] for e in body["entities"]} == {"Amina", "Lab", "Pump"}
    assert all(e["documents"] == ["lab.txt"] for e in body["entities"])
    assert sorted(r["relation_type"] for r in body["relations"]) == ["designs", "leads"]


def test_a_limit_keeps_only_edges_between_the_shown_nodes(client, db_session):
    headers, user_id = person(client, "alice-panel@example.com")
    make_graph(db_session, user_id)
    body = client.get("/graph?limit=1", headers=headers).json()
    assert len(body["entities"]) == 1 and body["relations"] == [] and body["total_entities"] == 3
    assert client.get("/graph?limit=5000", headers=headers).json()["max_nodes"] == 500  # the server cap


def test_another_user_sees_nothing(client, db_session):
    headers, user_id = person(client, "alice-panel@example.com")
    make_graph(db_session, user_id)
    entity_id = client.get("/graph", headers=headers).json()["entities"][0]["entity_id"]
    assert client.get(f"/graph/entities/{entity_id}", headers=headers).json()["name"] == "Lab"

    bob = register_user(client, "bob-panel@example.com")
    empty = client.get("/graph", headers=bob).json()
    assert (empty["entities"], empty["relations"], empty["total_entities"]) == ([], [], 0)
    assert client.get(f"/graph/entities/{entity_id}", headers=bob).status_code == 404
    assert client.get("/graph").status_code == 401
