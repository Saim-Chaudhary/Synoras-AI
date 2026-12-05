"""Stage 3: the graph API: caps, filters, neighbourhoods, search, focus, health and privacy."""

import pytest
from sqlalchemy import select

from app.models.chat import Chat, Message
from app.models.collection import Collection
from app.models.graph import GraphEntity, GraphEntityChunk
from app.models.retrieval import MessageRetrieval
from tests.test_retrieval import add_document, add_entity, person, relate

pytestmark = pytest.mark.integration


@pytest.fixture
def world(client, db_session):
    """Alice: document A (in collection "C") has Lab-Amina-Pump and a lonely "Spare";
    document B (Unsorted) has Okara-Ravi and also mentions Lab."""
    headers, user_id = person(client, "alice-view@example.com")
    collection = Collection(user_id=user_id, name="C")
    db_session.add(collection)
    db_session.flush()
    a, a_chunks = add_document(db_session, user_id, "a.txt", [("Amina leads the Lab.", 0.9), ("The Lab builds the Pump.", 0.5)])
    b, b_chunks = add_document(db_session, user_id, "b.txt", [("Ravi is in Okara. " * 30, 0.4)])
    a.collection_id = collection.collection_id
    ids = {}
    ids["Lab"] = add_entity(db_session, user_id, a, a_chunks, "Lab", 0.9)
    ids["Amina"] = add_entity(db_session, user_id, a, a_chunks[:1], "Amina", 0.1)
    ids["Pump"] = add_entity(db_session, user_id, a, a_chunks[1:], "Pump", 0.2)
    ids["Spare"] = add_entity(db_session, user_id, a, a_chunks[1:], "Spare", 0.3)
    ids["Okara"] = add_entity(db_session, user_id, b, b_chunks, "Okara", 0.4)
    ids["Ravi"] = add_entity(db_session, user_id, b, b_chunks, "Ravi", 0.5)
    db_session.add(GraphEntityChunk(entity_id=ids["Lab"].entity_id, chunk_id=b_chunks[0].chunk_id, document_id=b.document_id))
    relate(db_session, user_id, a, a_chunks[0], ids["Amina"], "leads", ids["Lab"])
    relate(db_session, user_id, a, a_chunks[1], ids["Lab"], "builds", ids["Pump"])
    relate(db_session, user_id, b, b_chunks[0], ids["Ravi"], "is in", ids["Okara"])
    for name, score in {"Lab": 9, "Amina": 5, "Pump": 4, "Ravi": 3, "Okara": 2, "Spare": 1}.items():
        ids[name].importance = score
    db_session.commit()
    return {
        "headers": headers,
        "user_id": user_id,
        "collection": collection.collection_id,
        "a": a.document_id,
        "b": b.document_id,
        "ids": {name: e.entity_id for name, e in ids.items()},
        "chunks": [c.chunk_id for c in a_chunks + b_chunks],
    }


def view(client, world, query: str = "") -> dict:
    response = client.get(f"/graph?{query}", headers=world["headers"])
    assert response.status_code == 200, response.text
    return response.json()


def named(body) -> list[str]:
    return [e["name"] for e in body["entities"]]


def test_the_overview_hides_unconnected_entities_unless_asked(client, world):
    body = view(client, world)
    assert named(body) == ["Lab", "Amina", "Pump", "Ravi", "Okara"]  # by importance
    assert (body["total_entities"], body["total_relations"], body["truncated"]) == (6, 3, False)
    assert (body["max_nodes"], body["documents"], body["mentions"]) == (120, [], [])
    assert "Spare" in named(view(client, world, "include_unconnected=true"))


def test_the_most_important_are_kept_under_the_cap_and_the_server_cap_wins(client, world, test_settings):
    body = view(client, world, "max_nodes=2")
    assert named(body) == ["Lab", "Amina"]
    assert body["truncated"] is True and body["matching_entities"] == 5
    assert [r["relation_type"] for r in body["relations"]] == ["leads"]  # only between shown nodes

    test_settings.graph_view_max_nodes = 3
    capped = view(client, world, "max_nodes=100")
    assert capped["max_nodes"] == 3 and len(capped["entities"]) == 3


def test_scope_by_collection_document_and_unsorted(client, world):
    assert named(view(client, world, f"collection_id={world['collection']}")) == ["Lab", "Amina", "Pump"]
    # B mentions Lab, but the Lab relations are supported by A only
    b = view(client, world, f"document_id={world['b']}&include_unconnected=true")
    assert named(b) == ["Lab", "Ravi", "Okara"] and b["total_relations"] == 1
    assert b["entities"][0]["documents"] == ["b.txt"]
    assert named(view(client, world, "unsorted=true")) == ["Ravi", "Okara"]
    both = view(client, world, f"document_id={world['a']}&document_id={world['b']}")
    assert both["total_entities"] == 6


def test_filters_by_type_and_connections(client, world, db_session):
    db_session.get(GraphEntity, world["ids"]["Amina"]).entity_type = "Person"
    db_session.commit()
    assert named(view(client, world, "entity_type=Person")) == ["Amina"]
    assert named(view(client, world, "min_connections=2")) == ["Lab"]


def test_search_and_focus_show_the_neighbourhood_to_a_depth(client, world):
    assert named(view(client, world, "search=amin")) == ["Amina", "Lab"]
    assert named(view(client, world, "search=amin&depth=2")) == ["Amina", "Lab", "Pump"]
    assert named(view(client, world, f"entity_id={world['ids']['Spare']}")) == ["Spare"]
    assert named(view(client, world, "search=nothing-here")) == []
    assert named(view(client, world, "search=%25")) == []  # a typed % is not a wildcard


def test_document_nodes_are_only_sent_when_asked(client, world):
    body = view(client, world, "include_documents=true")
    assert [d["name"] for d in body["documents"]] == ["a.txt", "b.txt"]
    lab = [(m["document_id"], m["count"]) for m in body["mentions"] if m["entity_id"] == world["ids"]["Lab"]]
    assert sorted(lab) == [(world["a"], 2), (world["b"], 1)]


def test_entity_detail_has_mentions_connections_and_sources(client, world):
    body = client.get(f"/graph/entities/{world['ids']['Lab']}", headers=world["headers"]).json()
    assert [(m["file_name"], m["count"]) for m in body["mentions"]] == [("a.txt", 2), ("b.txt", 1)]
    assert {(c["name"], c["relation_type"], c["direction"]) for c in body["connections"]} == {
        ("Amina", "leads", "in"),
        ("Pump", "builds", "out"),
    }
    assert [s["page_no"] for s in body["sources"]] == [1, 2, 1]
    assert body["sources"][-1]["text"].endswith("…") and len(body["sources"][-1]["text"]) == 301


@pytest.mark.parametrize(("typed", "first"), [("Am", "Amina"), ("mina", "Amina"), ("Aminna", "Amina"), ("oka", "Okara")])
def test_autocomplete_finds_prefixes_parts_and_typos(client, world, typed, first):
    found = client.get(f"/graph/search?q={typed}", headers=world["headers"]).json()
    assert found[0]["name"] == first


def test_autocomplete_is_limited(client, world):
    assert len(client.get("/graph/search?q=a&limit=2", headers=world["headers"]).json()) == 2
    assert client.get("/graph/search?q=%20", headers=world["headers"]).json() == []
    assert client.get("/graph/search?q=a&limit=100", headers=world["headers"]).status_code == 422


def test_the_focused_graph_of_chosen_entities_and_chunks(client, world):
    ids = world["ids"]
    body = client.post(
        "/graph/focus", json={"entity_ids": [ids["Amina"], ids["Pump"]]}, headers=world["headers"]
    ).json()
    # Lab was not used, but it connects the two
    assert named(body) == ["Amina", "Pump", "Lab"]
    assert body["used_entity_ids"] == [ids["Amina"], ids["Pump"]]
    assert sorted(r["relation_type"] for r in body["relations"]) == ["builds", "leads"]

    by_chunk = client.post("/graph/focus", json={"chunk_ids": [world["chunks"][2]]}, headers=world["headers"]).json()
    assert set(named(by_chunk)) == {"Lab", "Okara", "Ravi"}


def test_the_graph_of_a_saved_answer_uses_matches_and_cited_chunks_only(client, world, db_session):
    chat = Chat(user_id=world["user_id"], title="t")
    db_session.add(chat)
    db_session.flush()
    message = Message(chat_id=chat.chat_id, sender="assistant", text="x [1]")
    db_session.add(message)
    db_session.flush()
    sources = [{"chunk_id": world["chunks"][0], "cited": True}, {"chunk_id": world["chunks"][2], "cited": False}]
    db_session.add(
        MessageRetrieval(
            message_id=message.message_id, mode="graph", sources=sources,
            entity_ids=[], relation_ids=[], seed_ids=[world["ids"]["Pump"]],
        )
    )
    db_session.commit()

    body = client.get(f"/graph/answers/{message.message_id}", headers=world["headers"]).json()
    assert set(named(body)) == {"Pump", "Lab", "Amina"}  # nothing from the uncited chunk
    bob, _ = person(client, "bob-view@example.com")
    assert client.get(f"/graph/answers/{message.message_id}", headers=bob).status_code == 404


def test_health_per_document_and_collection(client, world, db_session):
    # every entity points its own way, except Spare, which points the same way as Pump
    for place, name in enumerate(["Lab", "Amina", "Pump", "Spare", "Okara", "Ravi"]):
        direction = 2 if name == "Spare" else place
        db_session.get(GraphEntity, world["ids"][name]).embedding = [1.0 if i == direction else 0.0 for i in range(768)]
    db_session.commit()

    body = client.get("/graph/health", headers=world["headers"]).json()

    assert body["overall"] == {
        "entities": 6, "relations": 3, "unconnected": 1, "suspected_duplicates": 1, "last_built": None,
    }
    a = next(d for d in body["documents"] if d["document_id"] == world["a"])
    assert (a["entities"], a["relations"], a["unconnected"]) == (4, 2, 1)
    quick = client.get("/graph/health?duplicates=false", headers=world["headers"]).json()
    assert quick["overall"]["suspected_duplicates"] is None and quick["overall"]["entities"] == 6
    [collection] = body["collections"]
    assert collection["entities"] == 4 and body["unsorted"]["entities"] == 3


def test_unconnected_entities_can_be_deleted(client, world, db_session):
    assert client.delete("/graph/unconnected?unsorted=true", headers=world["headers"]).json() == {"removed": 0}
    assert client.delete("/graph/unconnected", headers=world["headers"]).json() == {"removed": 1}
    db_session.expire_all()
    assert db_session.get(GraphEntity, world["ids"]["Spare"]) is None
    assert db_session.get(GraphEntity, world["ids"]["Lab"]) is not None


def test_a_user_never_sees_another_users_graph(client, world, db_session):
    bob, _ = person(client, "bob-view@example.com")
    ids = world["ids"]
    empty = client.get("/graph?include_unconnected=true&include_documents=true", headers=bob).json()
    assert empty["entities"] == [] and empty["total_entities"] == 0 and empty["documents"] == []
    for query in (f"collection_id={world['collection']}", f"document_id={world['a']}", f"entity_id={ids['Lab']}"):
        assert client.get(f"/graph?{query}", headers=bob).status_code == 404, query
    assert client.get("/graph?search=Lab", headers=bob).json()["entities"] == []
    assert client.get(f"/graph/entities/{ids['Lab']}", headers=bob).status_code == 404
    assert client.get("/graph/search?q=Lab", headers=bob).json() == []
    focus = client.post("/graph/focus", json={"entity_ids": [ids["Lab"]], "chunk_ids": world["chunks"]}, headers=bob)
    assert focus.json()["entities"] == []
    assert client.get("/graph/health", headers=bob).json()["overall"]["entities"] == 0
    assert client.delete("/graph/unconnected", headers=bob).json() == {"removed": 0}
    assert client.delete(f"/graph/unconnected?document_id={world['a']}", headers=bob).status_code == 404
    db_session.expire_all()
    assert db_session.scalar(select(GraphEntity).where(GraphEntity.entity_id == ids["Spare"])) is not None
    for path in ("/graph", "/graph/health", "/graph/search?q=a", f"/graph/entities/{ids['Lab']}"):
        assert client.get(path).status_code == 401, path
