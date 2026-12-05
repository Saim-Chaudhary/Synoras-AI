"""Stage 2: merge rules, merging, linking, generic names, importance, rebuild and the hub guard.

Fake models only: no Groq, no Ollama.
"""

import io

import pytest
from sqlalchemy import select

from app.models.document import Document, DocumentChunk
from app.models.graph import GraphEntity, GraphExtractionLog, GraphRelation
from app.rag import embeddings, extraction_llm
from app.rag.extraction_llm import Entity, Extraction
from app.rag.graph_rules import is_generic, never_merge
from tests.chat_helpers import FakeChat, models, register_user  # noqa: F401
from tests.test_graph import FakeEmbedder, model, rate_limit, test_settings, waits  # noqa: F401

pytestmark = pytest.mark.integration


# ---------- the plain rules ----------


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("Evaluation with Users", "Evaluation without Users"),
        ("Machine", "Metro ticket vending machine"),
        ("Error messages", "No error messages"),
        ("clear buttons", "unclear buttons"),
        ("high traffic", "low traffic"),
        ("WCAG 2.0", "WCAG 2.1"),
        ("Lab", "Solar Lab"),
    ],
)
def test_pairs_that_must_stay_apart(first, second):
    assert never_merge(first, second) and never_merge(second, first)


@pytest.mark.parametrize(
    ("first", "second"),
    [("Metro ticket machine", "Metro ticket vending machine"), ("Solar Lab", "solar lab"), ("Dr Khan", "Dr Amina Khan")],
)
def test_pairs_the_rules_leave_to_similarity(first, second):
    assert not never_merge(first, second)


@pytest.mark.parametrize(("name", "kind"), [("UX", "Concept"), ("AI", "Concept"), ("HCI", "Concept"), ("Okara", "Place")])
def test_acronyms_and_real_names_are_kept(name, kind):
    assert not is_generic(name, kind)


@pytest.mark.parametrize(
    ("name", "kind"), [("it", "Concept"), ("things", "Concept"), ("the example", "Concept"), ("Okara", "Other"), ("42", "Concept")]
)
def test_generic_names_are_dropped(name, kind):
    assert is_generic(name, kind)


# ---------- through the whole build ----------


class Named:
    """Extraction that returns exactly the entities listed for each piece's text."""

    def __init__(self, monkeypatch, model):
        self.model = model
        self.found: dict[str, list[tuple[str, str]]] = {}

        def for_tier(tier):
            named = self

            class Bound:
                def invoke(self, messages):
                    named.model.prompts.append(messages[0][1])
                    if named.model.errors:
                        raise named.model.errors.pop(0)
                    entities, number = [], 0
                    for piece in messages[1][1].split("[Piece ")[1:]:
                        number += 1
                        for key, listed in named.found.items():
                            if key in piece:
                                entities += [
                                    Entity(chunk=number, name=n, type=t, description=f"{n} in {key}") for n, t in listed
                                ]
                    value = Extraction(entities=entities, relations=[])
                    return {"parsed": value, "raw": None, "parsing_error": None}

            return Bound()

        model.for_tier = for_tier


class Angles(FakeEmbedder):
    """Gives chosen names vectors with a chosen similarity to each other."""

    def __init__(self, similarity: dict[str, float]):
        super().__init__()
        self.similarity = similarity  # name -> similarity to the first axis

    def embed_documents(self, texts):
        vectors = super().embed_documents(texts)
        for index, text in enumerate(texts):
            for name, close in self.similarity.items():
                if text.startswith(f"search_document: {name}."):
                    vector = [0.0] * 768
                    vector[767] = close
                    vector[600 + list(self.similarity).index(name)] = (1 - close**2) ** 0.5
                    vectors[index] = vector
        return vectors


@pytest.fixture
def named(monkeypatch, model):
    return Named(monkeypatch, model)


@pytest.fixture
def alice(client):
    return register_user(client, "alice-quality@example.com", "Alice")


def upload(client, headers, name: str, content: str) -> int:
    response = client.post("/documents", files={"file": (name, io.BytesIO(content.encode()))}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()["document_id"]


def names(db, client, headers) -> list[str]:
    user_id = client.get("/auth/me", headers=headers).json()["user_id"]
    db.expire_all()
    return sorted(db.scalars(select(GraphEntity.name).where(GraphEntity.user_id == user_id)))


def use_angles(monkeypatch, similarity):
    embedder = Angles(similarity)
    monkeypatch.setattr(embeddings, "build_model", lambda settings: embedder)


def test_very_similar_names_merge_without_asking(client, alice, db_session, named, model, monkeypatch):
    use_angles(monkeypatch, {"Metro ticket machine": 1.0, "Metro ticket vending machine": 0.99})
    named.found = {"one": [("Metro ticket machine", "Technology")], "two": [("Metro ticket vending machine", "Technology")]}
    upload(client, alice, "a.txt", "one")
    upload(client, alice, "b.txt", "two")
    assert len(names(db_session, client, alice)) == 1
    assert model.asked == []


@pytest.mark.parametrize(("answer", "left"), [([1], 1), ([], 2)])
def test_close_names_are_merged_only_when_the_model_says_yes(
    client, alice, db_session, named, model, monkeypatch, answer, left
):
    use_angles(monkeypatch, {"Ticket kiosk": 1.0, "Ticket booth system": 0.89})
    named.found = {"one": [("Ticket kiosk", "Technology")], "two": [("Ticket booth system", "Technology")]}
    model.same = answer
    upload(client, alice, "a.txt", "one")
    upload(client, alice, "b.txt", "two")

    assert len(names(db_session, client, alice)) == left
    [(schema, text)] = model.asked
    assert schema == "SamePairs" and "Ticket kiosk" in text and "Ticket booth system" in text
    log = db_session.scalars(select(GraphExtractionLog).where(GraphExtractionLog.chunk_id.is_(None))).all()
    assert any("merge check" in (row.note or "") for row in log)


@pytest.mark.parametrize(
    ("first", "second"),
    [("Evaluation with Users", "Evaluation without Users"), ("Machine", "Metro ticket vending machine")],
)
def test_the_known_cases_stay_apart_even_when_very_similar(
    client, alice, db_session, named, model, monkeypatch, first, second
):
    use_angles(monkeypatch, {first: 1.0, second: 0.99})
    named.found = {"one": [(first, "Method")], "two": [(second, "Method")]}
    model.same = [1]  # even a model that says yes is never asked
    upload(client, alice, "a.txt", "one")
    upload(client, alice, "b.txt", "two")
    assert names(db_session, client, alice) == sorted([first, second])
    assert model.asked == []


def test_known_names_are_given_to_the_model_and_generic_names_dropped(client, alice, db_session, named, model):
    named.found = {"one": [("Solar Lab", "Organization"), ("things", "Concept"), ("UX", "Concept"), ("Okara", "Other")]}
    upload(client, alice, "a.txt", "one")
    assert names(db_session, client, alice) == ["Solar Lab", "UX"]
    assert "Names already known" not in model.prompts[0]

    named.found["two"] = []
    upload(client, alice, "b.txt", "two")
    assert "Names already known" in model.prompts[-1] and "Solar Lab" in model.prompts[-1]


def test_the_linking_pass_adds_only_cross_piece_relations(client, alice, db_session, named, model, test_settings):
    test_settings.chunk_size = 20
    named.found = {"alpha": [("Alpha Lab", "Organization"), ("Beta Team", "Organization")], "omega": [("Omega Tool", "Technology")]}
    model.links = [
        ("Alpha Lab", "builds", "Omega Tool"),
        ("Alpha Lab", "knows", "Beta Team"),  # same piece: not a cross-piece link
        ("Alpha Lab", "uses", "Nobody"),
    ]
    document_id = upload(client, alice, "a.txt", "alpha part one.\n\nomega part two.")

    relations = client.get(f"/documents/{document_id}/graph", headers=alice).json()["relations"]
    assert [r["relation_type"] for r in relations] == ["builds"]
    relation = db_session.get(GraphRelation, relations[0]["relation_id"])
    assert relation.linked is True
    assert [kind for kind, _ in model.asked] == ["Links"]

    importance = dict(
        db_session.execute(select(GraphEntity.name, GraphEntity.importance).where(GraphEntity.user_id == relation.user_id)).all()
    )
    assert importance["Alpha Lab"] == 2 and importance["Beta Team"] == 1  # mentions + relations

    client.delete(f"/documents/{document_id}", headers=alice)
    db_session.expire_all()
    assert db_session.get(GraphRelation, relation.relation_id) is None


def test_a_deleted_documents_description_does_not_stay_behind(client, alice, db_session, named):
    named.found = {"one": [("Solar Lab", "Organization")], "two": [("Solar Lab", "Organization")]}
    first = upload(client, alice, "a.txt", "one")
    upload(client, alice, "b.txt", "two")
    entity = db_session.scalar(select(GraphEntity).where(GraphEntity.name == "Solar Lab", GraphEntity.description.like("%one")))
    assert entity is not None
    client.delete(f"/documents/{first}", headers=alice)
    db_session.expire_all()
    assert entity.description == "Solar Lab in two"


# ---------- rebuild ----------


def test_a_rebuild_swaps_in_the_new_graph_only_when_complete(client, alice, db_session, named, model):
    named.found = {"one": [("Old Name", "Concept")]}
    document_id = upload(client, alice, "a.txt", "one")
    url = f"/documents/{document_id}/rebuild-graph"

    named.found = {"one": [("New Name", "Concept")]}
    model.errors = [rate_limit("3600")] * 5  # cannot finish
    failed = client.post(url, headers=alice).json()
    assert failed["graph_status"] == "Ready" and "old graph is still in use" in failed["graph_error"]
    assert names(db_session, client, alice) == ["Old Name"]

    model.errors = []
    done = client.post(url, headers=alice).json()
    assert done["graph_status"] == "Ready" and done["graph_error"] is None
    assert names(db_session, client, alice) == ["New Name"]
    assert db_session.scalars(
        select(DocumentChunk.pending_extraction).where(DocumentChunk.document_id == document_id)
    ).all() == [None]
    assert db_session.get(Document, document_id).graph_built_at is not None


def test_a_collection_rebuild_and_privacy(client, alice, named):
    bob = register_user(client, "bob-quality@example.com")
    collection_id = client.post("/collections", json={"name": "C"}, headers=alice).json()["collection_id"]
    named.found = {"one": [("Solar Lab", "Organization")]}
    document_id = upload(client, alice, "a.txt", "one")
    client.patch(f"/documents/{document_id}", json={"collection_id": collection_id}, headers=alice)

    assert client.post(f"/collections/{collection_id}/rebuild-graph", headers=bob).status_code == 404
    assert client.post(f"/documents/{document_id}/rebuild-graph", headers=bob).status_code == 404
    assert client.post(f"/collections/{collection_id}/rebuild-graph", headers=alice).json() == {"queued": 1}


def test_a_failed_merge_question_keeps_both_and_the_graph_is_ready(
    client, alice, db_session, named, monkeypatch
):
    use_angles(monkeypatch, {"Ticket kiosk": 1.0, "Ticket booth system": 0.89})
    named.found = {"one": [("Ticket kiosk", "Technology")], "two": [("Ticket booth system", "Technology")]}

    def broken(pairs, tier, settings):
        raise extraction_llm.BadAnswer("nonsense", "m", 0.1)

    monkeypatch.setattr(extraction_llm, "ask_same", broken)
    upload(client, alice, "a.txt", "one")
    second = upload(client, alice, "b.txt", "two")
    assert len(names(db_session, client, alice)) == 2
    assert client.get(f"/documents/{second}", headers=alice).json()["graph_status"] == "Ready"


# ---------- the hub guard ----------


def test_only_a_few_relations_of_a_hub_are_followed(client, db_session, models, test_settings, monkeypatch):
    from app.rag import retrieval
    from tests.test_retrieval import QuestionEmbedder, add_document, add_entity, person, relate

    monkeypatch.setattr(embeddings, "build_model", lambda settings: QuestionEmbedder())
    headers, user_id = person(client, "hub@example.com")
    document, chunks = add_document(db_session, user_id, "h.txt", [("The hub.", 0.9)] + [(f"n{i}.", 0.1) for i in range(12)])
    hub = add_entity(db_session, user_id, document, chunks[:1], "Hub", 0.95)
    for i in range(1, 13):
        other = add_entity(db_session, user_id, document, [chunks[i]], f"Other {i}", 0.1)
        relate(db_session, user_id, document, chunks[0] if i == 12 else chunks[i], hub, f"r{i}", other)
    db_session.commit()
    test_settings.retrieval_seed_entities = 1
    test_settings.retrieval_hops = 1
    test_settings.retrieval_hub_degree = 5
    test_settings.retrieval_hub_neighbours = 3

    from contextlib import nullcontext

    found: dict = {}
    for _, values in retrieval.retrieve(user_id, "hub?", lambda: nullcontext(db_session), test_settings):
        found.update(values)

    labels = [r["label"] for r in found["relations"]]
    assert len(labels) == 3
    assert "r12" in labels  # supported by a chunk close to the question, so it is preferred


def test_a_rebuild_reports_its_own_progress(client, alice, db_session, named):
    named.found = {"one": [("Solar Lab", "Organization")]}
    document_id = upload(client, alice, "a.txt", "one")
    document = db_session.get(Document, document_id)
    document.graph_status = "Extracting"  # as while a rebuild runs
    db_session.commit()

    status = client.get(f"/documents/{document_id}", headers=alice).json()

    assert status["rebuilding"] is True and status["extracted_count"] == 0 and status["chunk_count"] == 1
