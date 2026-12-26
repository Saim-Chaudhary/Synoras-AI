"""The knowledge graph: extraction, merging, resuming, rate limits, failures and privacy.

A fake language model and a fake embedder: no Groq, no Ollama, no tokens.
"""

import io
import json
import re
from contextlib import nullcontext
from pathlib import Path

import groq
import httpx
import pytest
from langchain_core.messages import AIMessage
from pydantic import ValidationError
from sqlalchemy import select

from app.core.config import Settings
from app.models.graph import GraphEntity, GraphExtractionLog, GraphRelation
from app.rag import embeddings, extraction_llm, graph_build
from app.rag.extraction_llm import Entity, Extraction, Relation
from app.rag.graph_store import normalize_name
from app.routing.types import Tier
from app.workers import tasks
from app.workers.celery_app import celery_app
from tests.chat_helpers import register_user
from tests.conftest import TEST_JWT_SECRET

pytestmark = pytest.mark.integration

REAL_BUILD_EXTRACTOR = extraction_llm.build_extractor  # kept before the fake replaces it
SAMPLE_PDF = (Path(__file__).parent / "data" / "sample.pdf").read_bytes()
KNOWN = {
    "Solar Lab": "Organization",
    "Dr Amina Khan": "Person",
    "Ravi Engineering Works": "Organization",
    "Okara": "Place",
}
LINKS = [
    ("Dr Amina Khan", "leads", "Solar Lab"),
    ("Ravi Engineering Works", "is based in", "Okara"),
]


class FakeEmbedder:
    """Every different text gets its own direction, so nothing is merged by similarity."""

    def __init__(self):
        self.seen: dict[str, int] = {}

    def embed_documents(self, texts):
        vectors = []
        for text in texts:
            vector = [0.0] * 768
            vector[self.seen.setdefault(text, len(self.seen) % 768)] = 1.0
            vectors.append(vector)
        return vectors


class FakeModel:
    """Finds the KNOWN names in each piece. `errors` are raised first, one per call;
    a piece containing `poison` always gives an answer that does not fit the schema."""

    def __init__(self):
        self.calls: list[tuple[Tier, int]] = []
        self.errors: list[Exception] = []
        self.poison: str | None = None
        self.same: list[int] = []  # answer to a merge check
        self.links: list[tuple[str, str, str]] = []  # answer to the linking call
        self.asked: list[tuple[str, str]] = []  # (schema name, user text) of those calls
        self.prompts: list[str] = []  # system prompt of each extraction

    def judge(self, schema):
        model = self

        class Judge:
            def invoke(self, messages):
                model.asked.append((schema.__name__, messages[1][1]))
                if schema is extraction_llm.SamePairs:
                    value = schema(same=model.same)
                else:
                    value = schema(relations=[{"source": a, "label": b, "target": c} for a, b, c in model.links])
                return {"parsed": value, "raw": AIMessage(content=""), "parsing_error": None}

        return Judge()

    def for_tier(self, tier):
        model = self

        class Bound:
            def invoke(self, messages):
                model.prompts.append(messages[0][1])
                pieces = re.split(r"\[Piece \d+\]\n", messages[1][1])[1:]
                model.calls.append((tier, len(pieces)))
                if model.errors:
                    raise model.errors.pop(0)
                if model.poison and any(model.poison in p for p in pieces):
                    return {"parsed": None, "raw": AIMessage(content="nonsense"), "parsing_error": ValueError()}
                found = Extraction(entities=[], relations=[])
                for number, text in enumerate(pieces, start=1):
                    for name, kind in KNOWN.items():
                        if name.lower() in text.lower():
                            found.entities.append(Entity(chunk=number, name=name, type=kind, description=name))
                    for source, label, target in LINKS:
                        if source in text and target in text:
                            found.relations.append(Relation(chunk=number, source=source, target=target, label=label))
                usage = {"input_tokens": 300, "output_tokens": 100, "total_tokens": 400}
                return {"parsed": found, "raw": AIMessage(content="", usage_metadata=usage), "parsing_error": None}

        return Bound()


def rate_limit(retry_after: str | None = None):
    headers = {"retry-after": retry_after} if retry_after else {}
    response = httpx.Response(429, headers=headers, request=httpx.Request("POST", "https://example.test"))
    return groq.RateLimitError("slow down", response=response, body=None)


@pytest.fixture
def test_settings(tmp_path):
    return Settings(
        _env_file=None,
        jwt_secret=TEST_JWT_SECRET,
        upload_dir=tmp_path,
        chunk_size=120,
        chunk_overlap=0,
        groq_api_key="k",
        groq_model="openai/gpt-oss-20b",
        extraction_batch_size=2,
        extraction_max_pauses=1,
    )


@pytest.fixture(autouse=True)
def waits(monkeypatch):
    slept: list[float] = []
    real = graph_build.build_graph
    monkeypatch.setattr(tasks, "build_graph", lambda *args, **kwargs: real(*args, sleep=slept.append, **kwargs))
    return slept


@pytest.fixture(autouse=True)
def model(monkeypatch, db_session, test_settings):
    fake, embedder = FakeModel(), FakeEmbedder()
    monkeypatch.setattr(embeddings, "build_model", lambda settings: embedder)
    monkeypatch.setattr(
        extraction_llm,
        "build_extractor",
        lambda tier, settings, schema=Extraction: fake.for_tier(tier) if schema is Extraction else fake.judge(schema),
    )
    monkeypatch.setitem(celery_app.conf, "task_always_eager", True)
    monkeypatch.setattr(tasks, "get_session_factory", lambda: (lambda: nullcontext(db_session)))
    monkeypatch.setattr(tasks, "get_settings", lambda: test_settings)
    return fake


@pytest.fixture
def alice(client):
    return register_user(client, "alice-graph@example.com", "Alice")


@pytest.fixture
def bob(client):
    return register_user(client, "bob-graph@example.com", "Bob")


def upload(client, headers, name="solar.pdf", data=SAMPLE_PDF) -> int:
    response = client.post("/documents", files={"file": (name, io.BytesIO(data))}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()["document_id"]


def status(client, headers, document_id) -> dict:
    return client.get(f"/documents/{document_id}", headers=headers).json()


def graph(client, headers, document_id) -> tuple[set[str], set[tuple[str, str, str]]]:
    body = client.get(f"/documents/{document_id}/graph", headers=headers).json()
    names = {e["entity_id"]: e["name"] for e in body["entities"]}
    relations = {
        (names[r["source_entity_id"]], r["relation_type"], names[r["target_entity_id"]]) for r in body["relations"]
    }
    return set(names.values()), relations


def logs(db_session, document_id):
    statement = select(GraphExtractionLog).where(GraphExtractionLog.document_id == document_id)
    return list(db_session.scalars(statement.order_by(GraphExtractionLog.log_id)))


def test_an_answer_in_the_wrong_shape_is_a_failure_not_an_empty_result():
    # what gpt-oss-20b really sent in json_schema mode: the schema, with the data inside it
    echoed = {"description": "x", "properties": {"entities": {"items": [{"name": "Solar Lab"}]}}}
    with pytest.raises(ValidationError):
        Extraction.model_validate(echoed)


def test_indexing_is_followed_by_the_graph_with_counts_and_a_log(client, alice, db_session, model):
    document_id = upload(client, alice)
    document = status(client, alice, document_id)

    assert (document["status"], document["graph_status"], document["graph_error"]) == ("Indexed", "Ready", None)
    assert document["extracted_count"] == document["chunk_count"] > 2
    names, relations = graph(client, alice, document_id)
    assert names == set(KNOWN)
    assert relations <= set(LINKS) and relations
    assert (document["entity_count"], document["relation_count"]) == (len(names), len(relations))
    assert all(size <= 2 for _, size in model.calls)  # batched
    assert {tier for tier, _ in model.calls} == {Tier.SMALL_CLOUD}  # groq is the default
    rows = [r for r in logs(db_session, document_id) if r.chunk_id is not None]  # not the linking call
    assert len(rows) == document["chunk_count"]
    assert {r.status for r in rows} == {"Success"} and all(r.cost > 0 for r in rows)


def test_the_same_entity_in_two_documents_is_stored_once(client, alice, db_session):
    first = upload(client, alice, "a.txt", b"The Solar Lab designs pumps.")
    second = upload(client, alice, "b.txt", b"Dr Amina Khan leads the SOLAR LAB.")

    user_id = client.get("/auth/me", headers=alice).json()["user_id"]
    mine = (GraphEntity.user_id == user_id, GraphEntity.normalized_name == normalize_name("Solar Lab"))
    [lab] = db_session.scalars(select(GraphEntity).where(*mine)).all()
    assert "Solar Lab" in graph(client, alice, first)[0] & graph(client, alice, second)[0]

    # deleting one document keeps what the other still supports, and removes the rest
    client.delete(f"/documents/{second}", headers=alice)
    assert db_session.scalars(select(GraphEntity.name).where(GraphEntity.user_id == lab.user_id)).all() == ["Solar Lab"]
    assert db_session.scalars(select(GraphRelation).where(GraphRelation.user_id == lab.user_id)).all() == []


def test_similar_entities_are_merged_above_the_threshold(client, alice, db_session, monkeypatch):
    class Same(FakeEmbedder):
        def embed_documents(self, texts):
            return [[1.0] + [0.0] * 767 for _ in texts]

    monkeypatch.setattr(embeddings, "build_model", lambda settings: Same())
    document_id = upload(client, alice, "a.txt", b"Solar Lab. Ravi Engineering Works. Okara.")
    names, _ = graph(client, alice, document_id)
    assert len(names) == 2  # the two organizations merged; the place has another type


def test_a_rate_limit_is_waited_out(client, alice, model, waits, db_session):
    model.errors = [rate_limit("7"), rate_limit()]
    document_id = upload(client, alice, "a.txt", b"Solar Lab")
    assert status(client, alice, document_id)["graph_status"] == "Ready"
    assert waits == [7.0, 10.0]  # what the provider asked, then the doubled default
    assert logs(db_session, document_id)[0].status == "Retried"


def test_a_long_rate_limit_pauses_and_the_document_stays_searchable(client, alice, model):
    model.errors = [rate_limit("3600"), rate_limit("3600")]  # the first run and the one retry
    document_id = upload(client, alice, "a.txt", b"Solar Lab")
    document = status(client, alice, document_id)
    assert document["status"] == "Indexed"
    assert document["graph_status"] == "Failed" and "Rate limit" in document["graph_error"]
    assert client.post("/documents/search", json={"query": "Solar Lab"}, headers=alice).json()

    again = client.post(f"/documents/{document_id}/graph", headers=alice).json()
    assert again["graph_status"] == "Ready" and again["entity_count"] == 1


def test_a_bad_piece_is_logged_and_skipped_and_retry_reads_only_that_piece(client, alice, model, db_session):
    model.poison = "Okara"
    document_id = upload(client, alice)
    document = status(client, alice, document_id)

    assert document["status"] == "Indexed" and document["graph_status"] == "Failed"
    assert "could not be read" in document["graph_error"]
    assert 0 < document["extracted_count"] < document["chunk_count"] and document["entity_count"] > 0
    missing = document["chunk_count"] - document["extracted_count"]
    assert [r.status for r in logs(db_session, document_id)].count("Failed") == missing

    model.poison, model.calls = None, []
    again = client.post(f"/documents/{document_id}/graph", headers=alice).json()
    assert again["graph_status"] == "Ready"
    assert sum(size for _, size in model.calls) == missing  # finished pieces are not read again


def test_a_missing_key_fails_the_graph_only(client, alice, test_settings, monkeypatch):
    from app.routing.types import ModelCallError

    def no_key(tier, settings, schema=None):
        raise ModelCallError("not_configured", "Set GROQ_API_KEY and GROQ_MODEL in backend/.env.", tier)

    monkeypatch.setattr(extraction_llm, "build_extractor", no_key)
    document = status(client, alice, upload(client, alice))
    assert (document["status"], document["graph_status"]) == ("Indexed", "Failed")
    assert "GROQ_API_KEY" in document["graph_error"]


def test_the_ollama_provider_uses_the_local_tier(client, alice, test_settings, model):
    test_settings.extraction_provider = "ollama"
    document_id = upload(client, alice, "a.txt", b"Solar Lab")
    assert status(client, alice, document_id)["graph_status"] == "Ready"
    assert [tier for tier, _ in model.calls] == [Tier.LOCAL]


def test_the_router_provider_falls_back_upward(client, alice, test_settings, model, db_session):
    from app.routing.types import ModelCallError

    test_settings.extraction_provider = "router"
    model.errors = [ModelCallError("unavailable", "no Ollama", Tier.LOCAL)]
    document_id = upload(client, alice, "a.txt", b"hello")  # rated Low -> Local first
    assert [tier for tier, _ in model.calls] == [Tier.LOCAL, Tier.SMALL_CLOUD]
    assert logs(db_session, document_id)[0].complexity == "Low"


def test_reindexing_rebuilds_the_graph_without_duplicates(client, alice):
    document_id = upload(client, alice)
    before = graph(client, alice, document_id)
    client.post(f"/documents/{document_id}/reindex", headers=alice)
    assert graph(client, alice, document_id) == before


def test_another_user_cannot_see_or_build_the_graph(client, alice, bob, db_session):
    document_id = upload(client, alice)
    assert client.get(f"/documents/{document_id}/graph", headers=bob).status_code == 404
    assert client.post(f"/documents/{document_id}/graph", headers=bob).status_code == 404
    assert client.get(f"/documents/{document_id}/graph").status_code == 401

    # the same names in Bob's document make Bob's own entities, never shared ones
    upload(client, bob, "b.txt", b"Solar Lab")
    owners = db_session.scalars(select(GraphEntity.user_id).where(GraphEntity.normalized_name == "solar lab")).all()
    assert len(set(owners)) >= 2


# ---------- Groq: the method, the safety net, and what the page says ----------

# What Groq really sent: complete JSON, rejected only because of the tool name's case.
GOOD = {"entities": [{"chunk": 1, "name": "Solar Lab", "type": "Organization", "description": "a lab"}], "relations": []}
REJECTED = json.dumps({"name": "extraction", "arguments": GOOD})


def groq_400(failed_generation, code="tool_use_failed", message="attempted to call tool 'extraction'"):
    body = {"error": {"message": message, "code": code, "failed_generation": failed_generation}}
    response = httpx.Response(400, json=body, request=httpx.Request("POST", "https://example.test"))
    return groq.BadRequestError(f"Error code: 400 - {body}", response=response, body=body)


def test_groq_is_asked_with_strict_json_schema_and_no_tools(test_settings):
    chain = REAL_BUILD_EXTRACTOR(Tier.SMALL_CLOUD, test_settings)
    sent = chain.first.steps__["raw"].kwargs  # what is added to the request
    assert sent["response_format"]["type"] == "json_schema"
    assert sent["response_format"]["json_schema"]["strict"] is True
    assert "tools" not in sent
    schema = sent["response_format"]["json_schema"]["schema"]
    assert set(schema["required"]) == {"entities", "relations"} and schema["additionalProperties"] is False


@pytest.mark.parametrize(
    "failed_generation", [REJECTED, json.dumps(GOOD)], ids=["tool-call", "plain-json"]
)
def test_a_good_answer_inside_the_error_is_used(client, alice, model, db_session, failed_generation):
    model.errors = [groq_400(failed_generation)]
    document_id = upload(client, alice, "a.txt", b"Solar Lab")

    assert status(client, alice, document_id)["graph_status"] == "Ready"
    assert graph(client, alice, document_id)[0] == {"Solar Lab"}
    assert len(model.calls) == 1  # no second call was needed
    [row] = logs(db_session, document_id)
    assert row.status == "Retried" and "attempted to call tool" in row.note


def test_an_unusable_rejected_answer_is_retried_once(client, alice, model):
    model.errors = [groq_400('{"name": "extraction", "arguments": {"entities": [')]
    document_id = upload(client, alice, "a.txt", b"Solar Lab")
    assert status(client, alice, document_id)["graph_status"] == "Ready"
    assert len(model.calls) == 2


@pytest.mark.parametrize(
    ("error", "words"),
    [
        (groq_400("not json", message="SECRET-DETAIL"), "wrong format"),
        (groq_400(None, code="context_length_exceeded", message="SECRET-DETAIL"), "reported an error"),
    ],
    ids=["format", "other"],
)
def test_the_page_gets_a_short_reason_and_the_log_gets_the_full_text(client, alice, model, db_session, error, words):
    model.errors = [error, error]
    document_id = upload(client, alice, "a.txt", b"Solar Lab")
    document = status(client, alice, document_id)

    assert document["graph_status"] == "Failed"
    assert words in document["graph_error"] and "1 of 1" in document["graph_error"]
    assert "SECRET-DETAIL" not in document["graph_error"] and len(document["graph_error"]) < 120
    assert "SECRET-DETAIL" in logs(db_session, document_id)[-1].note
