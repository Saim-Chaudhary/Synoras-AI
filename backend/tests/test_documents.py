"""The knowledge base: upload, indexing, search, delete and privacy. Fake embedder, no Ollama.

Celery runs "eagerly": the job runs inside the upload request, so no worker or Redis is needed.
"""

import io
import re
import zlib
from contextlib import nullcontext
from pathlib import Path

import httpx
import pytest
from pypdf import PdfWriter
from sqlalchemy import select

from app.core.config import Settings
from app.models.document import DocumentChunk
from app.rag import embeddings, extraction_llm
from app.rag.chunking import split_pages
from app.workers import tasks
from app.workers.celery_app import celery_app
from tests.chat_helpers import register_user
from tests.conftest import TEST_JWT_SECRET

pytestmark = pytest.mark.integration

SAMPLE_PDF = (Path(__file__).parent / "data" / "sample.pdf").read_bytes()


class FakeEmbedder:
    """Counts words into 768 boxes, so texts that share words get similar vectors."""

    def __init__(self):
        self.texts: list[str] = []
        self.batches: list[int] = []
        self.error: Exception | None = None

    def embed_documents(self, texts):
        if self.error:
            raise self.error
        self.texts += texts
        self.batches.append(len(texts))
        vectors = []
        for text in texts:
            vector = [0.0] * 768
            vector[0] = 0.01  # never all zeros (cosine distance needs a direction)
            for word in re.findall(r"[a-z]+", text.split(": ", 1)[1].lower()):
                vector[zlib.crc32(word.encode()) % 768] += 1.0
            vectors.append(vector)
        return vectors


class NoGraph:
    def invoke(self, messages):
        return {"parsed": extraction_llm.Extraction(entities=[], relations=[]), "raw": None, "parsing_error": None}


@pytest.fixture
def test_settings(tmp_path):
    return Settings(
        _env_file=None,
        jwt_secret=TEST_JWT_SECRET,
        upload_dir=tmp_path,
        max_upload_mb=1,
        chunk_size=120,
        chunk_overlap=20,
        embedding_batch_size=2,
    )


@pytest.fixture(autouse=True)
def embedder(monkeypatch, db_session, test_settings):
    fake = FakeEmbedder()
    monkeypatch.setattr(embeddings, "build_model", lambda settings: fake)
    monkeypatch.setitem(celery_app.conf, "task_always_eager", True)
    monkeypatch.setattr(tasks, "get_session_factory", lambda: (lambda: nullcontext(db_session)))
    monkeypatch.setattr(tasks, "get_settings", lambda: test_settings)
    # indexing queues the graph job next; it has its own tests (test_graph.py)
    monkeypatch.setattr(extraction_llm, "build_extractor", lambda tier, settings, schema=None: NoGraph())
    return fake


@pytest.fixture
def alice(client):
    return register_user(client, "alice-docs@example.com", "Alice")


@pytest.fixture
def bob(client):
    return register_user(client, "bob-docs@example.com", "Bob")


def upload(client, headers, name: str, data: bytes):
    return client.post("/documents", files={"file": (name, io.BytesIO(data))}, headers=headers)


def status_of(client, headers, document_id: int) -> dict:
    return client.get(f"/documents/{document_id}", headers=headers).json()


def search(client, headers, query: str):
    return client.post("/documents/search", json={"query": query}, headers=headers)


def chunks_of(db_session, document_id: int) -> list[DocumentChunk]:
    statement = select(DocumentChunk).where(DocumentChunk.document_id == document_id)
    return list(db_session.scalars(statement.order_by(DocumentChunk.position)))


def stored_files(settings) -> list[Path]:
    return [path for path in settings.upload_dir.rglob("*") if path.is_file()]


def test_a_pdf_is_indexed_with_page_numbers_and_prefixes(client, alice, db_session, embedder):
    response = upload(client, alice, "solar.pdf", SAMPLE_PDF)
    assert response.status_code == 201, response.text
    document = status_of(client, alice, response.json()["document_id"])

    assert document["status"] == "Indexed" and document["failure_reason"] is None
    assert document["embedded_count"] == document["chunk_count"] > 2
    chunks = chunks_of(db_session, document["document_id"])
    assert len(chunks) == document["chunk_count"]
    assert {c.page_no for c in chunks} == {1, 2}
    assert embedder.texts == ["search_document: " + c.text for c in chunks]
    assert max(embedder.batches) <= 2  # sent in batches


def test_search_finds_the_right_page_and_uses_the_query_prefix(client, alice, embedder):
    upload(client, alice, "solar.pdf", SAMPLE_PDF)
    hits = search(client, alice, "Who leads the Solar Lab? Dr Amina Khan leads").json()
    assert "Amina Khan" in hits[0]["text"] and hits[0]["page_no"] == 1
    assert hits[0]["file_name"] == "solar.pdf"
    assert hits[0]["score"] >= hits[-1]["score"]
    assert embedder.texts[-1].startswith("search_query: Who leads")


@pytest.mark.parametrize(("name", "kind"), [("notes.txt", "TXT"), ("README.MD", "MD")])
def test_text_and_markdown_files_are_indexed_without_page_numbers(client, alice, db_session, name, kind):
    document = upload(client, alice, name, b"Plain words about pumps.").json()
    assert (document["file_type"], document["status"]) == (kind, "Indexed")
    assert [c.page_no for c in chunks_of(db_session, document["document_id"])] == [None]


def test_a_pdf_without_text_fails_with_a_clear_reason(client, alice, db_session):
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    buffer = io.BytesIO()
    writer.write(buffer)

    document = upload(client, alice, "scan.pdf", buffer.getvalue()).json()

    assert document["status"] == "Failed"
    assert "No text could be extracted" in document["failure_reason"]
    assert chunks_of(db_session, document["document_id"]) == []


def test_a_damaged_pdf_fails_instead_of_staying_in_processing(client, alice):
    document = upload(client, alice, "broken.pdf", b"%PDF-1.4 this is not really a pdf").json()
    assert document["status"] == "Failed" and document["failure_reason"]


def test_if_ollama_is_down_the_document_fails_and_reindex_repairs_it(client, alice, embedder, db_session):
    embedder.error = httpx.ConnectError("refused")
    document = upload(client, alice, "notes.txt", b"Some words.").json()
    assert document["status"] == "Failed" and "Cannot connect to Ollama" in document["failure_reason"]

    embedder.error = None
    again = client.post(f"/documents/{document['document_id']}/reindex", headers=alice).json()
    assert again["status"] == "Indexed" and again["failure_reason"] is None
    client.post(f"/documents/{document['document_id']}/reindex", headers=alice)
    assert len(chunks_of(db_session, document["document_id"])) == 1  # not doubled


def test_if_the_job_cannot_be_queued_the_document_says_why(client, alice, monkeypatch):
    def redis_down(*args, **kwargs):
        raise ConnectionError("no redis")

    monkeypatch.setattr(tasks.index_document_task, "apply_async", redis_down)
    document = upload(client, alice, "notes.txt", b"Some words.").json()
    assert document["status"] == "Failed" and "Redis" in document["failure_reason"]


@pytest.mark.parametrize(
    ("name", "data", "status"),
    [
        ("virus.exe", b"MZ", 415),
        ("picture.pdf", b"\x89PNG not a pdf", 415),
        ("binary.txt", b"abc\x00def", 415),
        ("empty.txt", b"", 422),
        ("big.txt", b"a" * (1024 * 1024 + 1), 413),
    ],
    ids=["wrong-extension", "fake-pdf", "binary-txt", "empty", "too-big"],
)
def test_bad_files_are_rejected_and_nothing_is_stored(client, alice, test_settings, name, data, status):
    assert upload(client, alice, name, data).status_code == status
    assert client.get("/documents", headers=alice).json() == []
    assert stored_files(test_settings) == []


def test_a_folder_in_the_file_name_is_ignored(client, alice, test_settings):
    document = upload(client, alice, "../../evil.txt", b"words").json()
    assert document["file_name"] == "evil.txt"
    [stored] = stored_files(test_settings)
    assert stored.is_relative_to(test_settings.upload_dir) and stored.name != "evil.txt"


def test_delete_removes_the_row_the_chunks_and_the_file(client, alice, db_session, test_settings):
    document_id = upload(client, alice, "solar.pdf", SAMPLE_PDF).json()["document_id"]
    assert len(stored_files(test_settings)) == 1

    assert client.delete(f"/documents/{document_id}", headers=alice).status_code == 204

    assert client.get(f"/documents/{document_id}", headers=alice).status_code == 404
    assert chunks_of(db_session, document_id) == []
    assert stored_files(test_settings) == []


def test_a_user_can_never_see_or_touch_another_users_documents(client, alice, bob):
    document_id = upload(client, alice, "solar.pdf", SAMPLE_PDF).json()["document_id"]

    assert client.get("/documents", headers=bob).json() == []
    assert client.get(f"/documents/{document_id}", headers=bob).status_code == 404
    assert client.post(f"/documents/{document_id}/reindex", headers=bob).status_code == 404
    assert client.delete(f"/documents/{document_id}", headers=bob).status_code == 404
    assert search(client, bob, "Who leads the Solar Lab?").json() == []
    upload(client, bob, "mine.txt", b"Bob writes about bread.")
    assert {hit["file_name"] for hit in search(client, bob, "Solar Lab").json()} == {"mine.txt"}
    assert client.get(f"/documents/{document_id}", headers=alice).status_code == 200


def test_every_document_endpoint_needs_a_login(client):
    assert client.get("/documents").status_code == 401
    assert client.get("/documents/1").status_code == 401
    assert client.delete("/documents/1").status_code == 401
    assert client.post("/documents/1/reindex").status_code == 401
    assert upload(client, {}, "a.txt", b"x").status_code == 401
    assert client.post("/documents/search", json={"query": "x"}).status_code == 401


def test_chunks_overlap_and_keep_their_page():
    chunks = split_pages([(1, "alpha beta gamma delta " * 10), (2, "short")], size=60, overlap=20)
    assert [c.position for c in chunks] == list(range(len(chunks)))
    assert all(len(c.text) <= 60 for c in chunks)
    assert chunks[0].text.split()[-1] in chunks[1].text
    assert chunks[-1].page_no == 2
