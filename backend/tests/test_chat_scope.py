"""Stage 5: answering within a scope, citation clean-up, and opening a cited passage."""

from contextlib import nullcontext

import pytest

from app.models.collection import Collection
from app.rag import embeddings, retrieval
from app.rag.citations import cited_numbers, clean_citations
from app.routing.types import Tier
from app.services.graph_service import Scope
from tests.chat_helpers import FakeChat, chat_settings, models, read_events, register_user  # noqa: F401
from tests.test_retrieval import QuestionEmbedder, add_document, add_entity, person, relate

pytestmark = pytest.mark.integration


@pytest.fixture
def test_settings():
    settings = chat_settings()
    settings.retrieval_vector_chunks = 2
    return settings


@pytest.fixture(autouse=True)
def embedder(monkeypatch):
    monkeypatch.setattr(embeddings, "build_model", lambda settings: QuestionEmbedder())


@pytest.fixture
def world(client, db_session):
    """Document IN (collection "C") and document OUT share the entity "Lab". OUT also relates
    Lab to "Secret", so only a leak across documents could reach it."""
    headers, user_id = person(client, "alice-scope@example.com")
    collection = Collection(user_id=user_id, name="C")
    db_session.add(collection)
    db_session.flush()
    inside, in_chunks = add_document(db_session, user_id, "in.txt", [("The Lab is inside.", 0.5)])
    outside, out_chunks = add_document(db_session, user_id, "out.txt", [("OUTSIDE-FACT about the Lab.", 0.99)])
    inside.collection_id = collection.collection_id
    lab = add_entity(db_session, user_id, inside, in_chunks, "Lab", 0.9)
    secret = add_entity(db_session, user_id, outside, out_chunks, "Secret", 0.8)
    relate(db_session, user_id, outside, out_chunks[0], lab, "hides", secret)
    db_session.commit()
    return {
        "headers": headers,
        "user_id": user_id,
        "collection": collection.collection_id,
        "inside": inside.document_id,
        "outside": outside.document_id,
        "chunk": in_chunks[0].chunk_id,
    }


def run(db_session, user_id, settings, scope) -> dict:
    found: dict = {}
    for _, values in retrieval.retrieve(user_id, "lab?", lambda: nullcontext(db_session), settings, scope):
        found.update(values)
    return found


@pytest.mark.parametrize("by", ["collection", "documents"])
def test_the_scope_limits_passages_entities_and_graph_expansion(db_session, world, test_settings, by):
    scope = (
        Scope(collection_id=world["collection"]) if by == "collection" else Scope(document_ids=(world["inside"],))
    )
    found = run(db_session, world["user_id"], test_settings, scope)

    assert [s.file_name for s in found["sources"]] == ["in.txt"]
    assert [e["name"] for e in found["seeds"]] == ["Lab"]
    assert [e["name"] for e in found["entities"]] == ["Lab"]  # the relation lives outside the scope
    assert found["relations"] == []

    everything = run(db_session, world["user_id"], test_settings, None)
    assert {s.file_name for s in everything["sources"]} == {"in.txt", "out.txt"}
    assert {e["name"] for e in everything["entities"]} == {"Lab", "Secret"}


def test_an_empty_or_foreign_selection_finds_nothing(db_session, world, test_settings):
    assert run(db_session, world["user_id"], test_settings, Scope(document_ids=(-1,)))["sources"] == []
    assert run(db_session, world["user_id"], test_settings, Scope(collection_id=-1))["sources"] == []


def ask(client, headers, scope: dict | None, answer_models, reply: str):
    answer_models[Tier.LOCAL] = fake = FakeChat(replies=((reply,),))
    chat_id = client.post("/chats", headers=headers).json()["chat_id"]
    body = {"action": "send", "text": "hello, the lab?"}
    if scope:
        body["scope"] = scope
    with client.stream("POST", f"/chats/{chat_id}/messages", json=body, headers=headers) as response:
        assert response.status_code == 200, response.read()
        events = read_events(response)
    return chat_id, dict(events), fake


def test_the_chat_request_carries_the_scope_and_stray_numbers_are_removed(client, world, models):
    scope = {"mode": "documents", "document_ids": [world["inside"]]}
    chat_id, events, fake = ask(client, world["headers"], scope, models, "It is inside [1] indeed [4].")

    assert "OUTSIDE-FACT" not in fake.stream_calls[-1][0]["content"]
    assert events["sources"]["text"] == "It is inside [1] indeed."
    assert [(s["number"], s["cited"]) for s in events["sources"]["sources"]] == [(1, True)]
    reply = client.get(f"/chats/{chat_id}", headers=world["headers"]).json()["messages"][-1]
    assert reply["text"] == "It is inside [1] indeed."
    assert reply["retrieval"]["sources"][0]["chunk_id"] == world["chunk"]


def test_no_scope_means_no_search(client, world, models):
    _, events, _ = ask(client, world["headers"], None, models, "Plain [4].")
    assert "sources" not in events  # and ordinary answers are not edited


@pytest.mark.parametrize(
    "scope", [{"mode": "collection"}, {"mode": "documents"}, {"mode": "nothing"}], ids=["no-id", "no-ids", "bad"]
)
def test_a_wrong_scope_is_rejected(client, world, scope):
    chat_id = client.post("/chats", headers=world["headers"]).json()["chat_id"]
    body = {"action": "send", "text": "hi", "scope": scope}
    assert client.post(f"/chats/{chat_id}/messages", json=body, headers=world["headers"]).status_code == 422


def test_a_cited_passage_can_be_opened_by_its_owner_only(client, world):
    url = f"/documents/chunks/{world['chunk']}"
    body = client.get(url, headers=world["headers"]).json()
    assert body == {"chunk_id": world["chunk"], "file_name": "in.txt", "page_no": 1, "text": "The Lab is inside."}
    bob = register_user(client, "bob-scope@example.com")
    assert client.get(url, headers=bob).status_code == 404
    assert client.get(url).status_code == 401


@pytest.mark.parametrize(
    ("answer", "cleaned"),
    [
        ("A [1] b [4].", "A [1] b."),
        ("Both [1, 4] and [2][9]", "Both [1] and [2]"),
        ("Lenticular 【2†L1-L3】 and 【7】 end", "Lenticular [2] and end"),
        ("Joined pumps[2] kept, items[4] too", "Joined pumps[2] kept, items[4] too"),
        ("Code `a [4]` and\n```\nx = y [4]\n```\nafter [4]", "Code `a [4]` and\n```\nx = y [4]\n```\nafter"),
        ("A link [4](https://example.com)", "A link [4](https://example.com)"),
    ],
)
def test_citation_clean_up(answer, cleaned):
    assert clean_citations(answer, {1, 2, 3}) == cleaned


def test_numbers_in_code_do_not_count_as_citations():
    assert cited_numbers("see [1] and `x[2]`\n```\n[3]\n```") == {1}
