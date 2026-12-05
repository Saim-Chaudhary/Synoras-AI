"""Chat with the knowledge base: graph retrieval, sources, events and privacy.

A small hand-made graph with hand-made vectors, a fake chat model and a fake embedder.
"""

from datetime import datetime, timezone

import httpx
import pytest

from app.models.document import Document, DocumentChunk
from app.models.graph import GraphEntity, GraphEntityChunk, GraphRelation, GraphRelationChunk
from app.rag import embeddings
from app.rag.retrieval import cited_numbers
from app.routing.types import Tier
from tests.chat_helpers import FakeChat, chat_settings, models, names, read_events, register_user  # noqa: F401

pytestmark = pytest.mark.integration

QUESTION = "hello, who leads the lab?"  # rated Low


def vector(closeness: float, other: int) -> list[float]:
    """A unit vector whose similarity to the question (1, 0, 0, ...) is `closeness`."""
    result = [0.0] * 768
    result[0] = closeness
    result[other] = (1 - closeness**2) ** 0.5
    return result


class QuestionEmbedder:
    error: Exception | None = None

    def embed_documents(self, texts):
        if self.error:
            raise self.error
        return [[1.0] + [0.0] * 767 for _ in texts]


@pytest.fixture
def test_settings():
    settings = chat_settings()
    settings.retrieval_seed_entities = 1
    settings.retrieval_vector_chunks = 1
    settings.retrieval_max_chunks = 3
    return settings


@pytest.fixture(autouse=True)
def embedder(monkeypatch):
    fake = QuestionEmbedder()
    monkeypatch.setattr(embeddings, "build_model", lambda settings: fake)
    return fake


def person(client, email):
    headers = register_user(client, email)
    return headers, client.get("/auth/me", headers=headers).json()["user_id"]


@pytest.fixture
def alice(client):
    return person(client, "alice-rag@example.com")


def add_document(db, user_id, name, texts_and_closeness, graph_status="Ready"):
    document = Document(
        user_id=user_id, file_name=name, file_path="x", file_type="TXT", status="Indexed",
        graph_status=graph_status, embedding_model="nomic-embed-text",
    )
    db.add(document)
    db.flush()
    chunks = []
    for position, (text, closeness) in enumerate(texts_and_closeness):
        chunk = DocumentChunk(
            document_id=document.document_id, position=position, page_no=position + 1, text=text,
            embedding=vector(closeness, position + 1), extracted_at=datetime.now(timezone.utc),
        )
        db.add(chunk)
        chunks.append(chunk)
    db.flush()
    return document, chunks


def add_entity(db, user_id, document, chunks, name, closeness):
    entity = GraphEntity(
        user_id=user_id, name=name, normalized_name=name.lower(), entity_type="Concept",
        embedding=vector(closeness, 400),
    )
    db.add(entity)
    db.flush()
    for chunk in chunks:
        db.add(GraphEntityChunk(entity_id=entity.entity_id, chunk_id=chunk.chunk_id, document_id=document.document_id))
    db.flush()
    return entity


def relate(db, user_id, document, chunk, source, label, target):
    relation = GraphRelation(
        user_id=user_id, source_entity_id=source.entity_id, target_entity_id=target.entity_id, relation_type=label
    )
    db.add(relation)
    db.flush()
    db.add(GraphRelationChunk(relation_id=relation.relation_id, chunk_id=chunk.chunk_id, document_id=document.document_id))
    db.flush()


def make_graph(db, user_id):
    """Amina -leads-> Lab -designs-> Pump. The answer about the pump's maker is in a chunk that
    looks nothing like the question; five distractors look much more like it."""
    document, chunks = add_document(
        db,
        user_id,
        "lab.txt",
        [("Amina leads the Lab.", 0.95), ("The Lab designs the Pump.", 0.3), ("SECRET-MAKER builds the Pump.", 0.05)]
        + [(f"Distractor {n}.", 0.8 - n / 100) for n in range(5)],
    )
    amina = add_entity(db, user_id, document, chunks[:1], "Amina", 0.9)
    lab = add_entity(db, user_id, document, chunks[:2], "Lab", 0.5)
    pump = add_entity(db, user_id, document, chunks[1:3], "Pump", 0.2)
    relate(db, user_id, document, chunks[0], amina, "leads", lab)
    relate(db, user_id, document, chunks[1], lab, "designs", pump)
    db.commit()
    return document


def ask(client, headers, text=QUESTION, use_knowledge=True, chat_id=None):
    chat_id = chat_id or client.post("/chats", headers=headers).json()["chat_id"]
    body = {"action": "send", "text": text, "use_knowledge": use_knowledge}
    with client.stream("POST", f"/chats/{chat_id}/messages", json=body, headers=headers) as response:
        return chat_id, read_events(response)


def system_prompt(fake: FakeChat) -> str:
    return fake.stream_calls[-1][0]["content"]


def test_graph_expansion_reaches_the_chunk_that_similarity_search_would_miss(
    client, alice, db_session, models, test_settings
):
    headers, user_id = alice
    make_graph(db_session, user_id)
    fake = models[Tier.LOCAL] = FakeChat(replies=(("SECRET-MAKER [3].",),))

    test_settings.retrieval_hops = 0  # no expansion: only what is near the question
    ask(client, headers)
    assert "SECRET-MAKER" not in system_prompt(fake)

    test_settings.retrieval_hops = 2
    _, events = ask(client, headers)
    assert "SECRET-MAKER builds the Pump." in system_prompt(fake)
    assert "Amina leads Lab" in system_prompt(fake)
    assert "Distractor" not in system_prompt(fake)


def test_the_events_come_in_order_and_the_sources_are_saved(client, alice, db_session, models):
    headers, user_id = alice
    make_graph(db_session, user_id)
    models[Tier.LOCAL] = FakeChat(replies=(("Amina leads it [1].",),))

    chat_id, events = ask(client, headers)

    assert names(events) == [
        "start", "retrieval_started", "entities_found", "graph_expanded", "chunks_collected",
        "token", "sources", "done",
    ]
    data = dict(events)
    assert data["retrieval_started"] == {"knowledge_base": "personal", "graph_ready": True}
    assert [e["name"] for e in data["entities_found"]["entities"]] == ["Amina"]
    assert {e["name"]: e["hop"] for e in data["graph_expanded"]["entities"]} == {"Amina": 0, "Lab": 1, "Pump": 2}
    assert data["sources"]["mode"] == "graph" and data["sources"]["relation_count"] == 2
    assert [s["cited"] for s in data["sources"]["sources"]] == [True, False, False]

    reply = client.get(f"/chats/{chat_id}", headers=headers).json()["messages"][-1]
    assert reply["retrieval"]["mode"] == "graph" and reply["retrieval"]["entity_count"] == 3
    first = reply["retrieval"]["sources"][0]
    assert (first["file_name"], first["page_no"], first["cited"]) == ("lab.txt", 1, True)
    assert "text" not in first  # no copy of the document's words is kept


def test_without_the_toggle_nothing_is_searched(client, alice, db_session, models):
    headers, user_id = alice
    make_graph(db_session, user_id)
    fake = models[Tier.LOCAL] = FakeChat()
    chat_id, events = ask(client, headers, use_knowledge=False)
    assert "retrieval_started" not in names(events) and "sources" not in names(events)
    assert "Amina leads the Lab." not in system_prompt(fake)
    assert client.get(f"/chats/{chat_id}", headers=headers).json()["messages"][-1]["retrieval"] is None


def test_another_users_documents_are_never_retrieved(client, alice, db_session, models):
    _, user_id = alice
    make_graph(db_session, user_id)
    bob, _ = person(client, "bob-rag@example.com")
    fake = models[Tier.LOCAL] = FakeChat()

    _, events = ask(client, bob, "hello, who is Amina?")

    data = dict(events)
    assert data["entities_found"]["entities"] == [] and data["chunks_collected"]["chunks"] == []
    assert data["sources"]["mode"] == "none"
    assert "No sources were found." in system_prompt(fake) and "Amina leads" not in system_prompt(fake)


def test_duplicate_and_wrong_links_cannot_push_out_the_closest_text(client, alice, db_session, models):
    headers, user_id = alice
    document, chunks = add_document(
        db_session, user_id, "m.txt",
        [("The machine takes cash and cards.", 0.9)] + [(f"Unrelated {n}.", 0.1) for n in range(6)],
    )
    # the same thing twice, and a wrong relation to unrelated text; the good chunk has NO entity
    first = add_entity(db_session, user_id, document, chunks[1:4], "Machine", 0.95)
    second = add_entity(db_session, user_id, document, chunks[4:7], "Metro machine", 0.94)
    relate(db_session, user_id, document, chunks[2], first, "is not", second)
    db_session.commit()
    fake = models[Tier.LOCAL] = FakeChat()

    ask(client, headers)

    assert "takes cash and cards" in system_prompt(fake)
    assert system_prompt(fake).count("(m.txt, page") == 3  # never more than the limit


def test_a_document_without_a_graph_is_still_found_by_similarity(client, alice, db_session, models):
    headers, user_id = alice
    add_document(db_session, user_id, "new.txt", [("Fresh facts.", 0.9)], graph_status="Pending")
    db_session.commit()
    models[Tier.LOCAL] = FakeChat()
    _, events = ask(client, headers)
    data = dict(events)
    assert data["retrieval_started"]["graph_ready"] is False
    assert data["sources"]["mode"] == "similarity" and data["sources"]["sources"][0]["file_name"] == "new.txt"


def test_if_the_embedding_model_is_down_the_user_is_told(client, alice, db_session, models, embedder):
    headers, user_id = alice
    make_graph(db_session, user_id)
    embedder.error = httpx.ConnectError("refused")
    fake = models[Tier.LOCAL] = FakeChat()
    _, events = ask(client, headers)
    assert names(events) == ["start", "error"]
    assert "Cannot connect to Ollama" in dict(events)["error"]["message"]
    assert fake.stream_calls == []  # no answer without the sources the user asked for


@pytest.mark.parametrize(
    ("answer", "numbers"),
    [("A [1] and [2][3].", {1, 2, 3}), ("B [1, 4]", {1, 4}), ("C 【2†L1-L3】", {2}), ("no citation [x] 5", set())],
)
def test_citations_are_read(answer, numbers):
    assert cited_numbers(answer) == numbers
