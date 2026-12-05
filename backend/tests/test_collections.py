"""Collections, limits, duplicate files and safe deletion. Fake models: no Groq, no Ollama."""

import importlib.util
import io
from pathlib import Path

import pytest
from sqlalchemy import select, text

from app.models.document import Document, DocumentChunk
from app.models.graph import GraphEntity, GraphEntityChunk, GraphRelation, GraphRelationChunk
from app.rag import embeddings, graph_build
from app.rag.indexing import index_document
from tests.chat_helpers import register_user
from tests.test_graph import model, test_settings, waits  # noqa: F401  (fixtures: fake LLM and embedder)

pytestmark = pytest.mark.integration


@pytest.fixture
def alice(client):
    return register_user(client, "alice-coll@example.com", "Alice")


@pytest.fixture
def bob(client):
    return register_user(client, "bob-coll@example.com", "Bob")


def upload(client, headers, name: str, content: str, collection_id: int | None = None):
    data = {} if collection_id is None else {"collection_id": str(collection_id)}
    return client.post("/documents", files={"file": (name, io.BytesIO(content.encode()))}, data=data, headers=headers)


def new_collection(client, headers, name: str = "Thesis") -> int:
    response = client.post("/collections", json={"name": name}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()["collection_id"]


def overview(client, headers) -> dict:
    return client.get("/collections", headers=headers).json()


def me(client, headers) -> int:
    return client.get("/auth/me", headers=headers).json()["user_id"]


def entities(db, user_id: int) -> dict[str, int]:
    """Each entity name with the number of chunks that mention it."""
    rows = db.execute(
        select(GraphEntity.name, GraphEntityChunk.chunk_id)
        .join(GraphEntityChunk, GraphEntityChunk.entity_id == GraphEntity.entity_id)
        .where(GraphEntity.user_id == user_id)
    ).all()
    counts: dict[str, int] = {}
    for name, _ in rows:
        counts[name] = counts.get(name, 0) + 1
    return counts


# ---------- collections ----------


def test_create_list_rename_and_names_are_unique_per_user(client, alice, bob):
    collection_id = new_collection(client, alice, "  Thesis ")
    assert client.post("/collections", json={"name": "thesis"}, headers=alice).status_code == 409
    assert client.post("/collections", json={"name": "   "}, headers=alice).status_code == 422
    new_collection(client, bob, "Thesis")  # another user may use the same name

    renamed = client.patch(f"/collections/{collection_id}", json={"name": "Notes", "description": "d"}, headers=alice)
    assert (renamed.json()["name"], renamed.json()["description"]) == ("Notes", "d")
    [listed] = overview(client, alice)["collections"]
    assert (listed["name"], listed["document_count"]) == ("Notes", 0)


def test_documents_are_counted_per_collection_with_graph_health(client, alice):
    collection_id = new_collection(client, alice)
    upload(client, alice, "a.txt", "Dr Amina Khan leads Solar Lab", collection_id)
    upload(client, alice, "b.txt", "Okara")

    body = overview(client, alice)

    [listed] = body["collections"]
    assert listed["document_count"] == 1
    assert listed["graph"] == {"ready": 1, "working": 0, "failed": 0, "entities": 2, "relations": 1}
    assert body["unsorted"]["document_count"] == 1 and body["total_documents"] == 2
    assert (body["max_documents"], body["max_per_collection"], body["max_upload_mb"]) == (200, 50, 20)


def test_moving_a_document_in_and_out(client, alice):
    collection_id = new_collection(client, alice)
    document = upload(client, alice, "a.txt", "Okara").json()
    assert document["collection_id"] is None
    url = f"/documents/{document['document_id']}"

    assert client.patch(url, json={"collection_id": collection_id}, headers=alice).json()["collection_id"] == collection_id
    assert client.patch(url, json={"collection_id": None}, headers=alice).json()["collection_id"] is None
    assert client.patch(url, json={}, headers=alice).status_code == 422  # say where to, even for Unsorted


@pytest.mark.parametrize(("choice", "left"), [("keep", 1), ("delete", 0)])
def test_deleting_a_collection_asks_what_happens_to_its_documents(client, alice, db_session, test_settings, choice, left):
    collection_id = new_collection(client, alice)
    upload(client, alice, "a.txt", "Solar Lab", collection_id)

    assert client.delete(f"/collections/{collection_id}", headers=alice).status_code == 422  # no silent default
    assert client.delete(f"/collections/{collection_id}?documents={choice}", headers=alice).status_code == 204

    documents = client.get("/documents", headers=alice).json()
    assert len(documents) == left and all(d["collection_id"] is None for d in documents)
    assert len(entities(db_session, me(client, alice))) == left
    assert len([p for p in test_settings.upload_dir.rglob("*") if p.is_file()]) == left


def test_another_user_cannot_see_or_use_my_collections(client, alice, bob):
    mine = new_collection(client, alice)
    assert overview(client, bob)["collections"] == []
    assert client.patch(f"/collections/{mine}", json={"name": "x"}, headers=bob).status_code == 404
    assert client.delete(f"/collections/{mine}?documents=delete", headers=bob).status_code == 404
    assert upload(client, bob, "b.txt", "Okara", mine).status_code == 404
    document_id = upload(client, bob, "c.txt", "Sahiwal").json()["document_id"]
    assert client.patch(f"/documents/{document_id}", json={"collection_id": mine}, headers=bob).status_code == 404
    assert client.get("/collections").status_code == 401


# ---------- limits ----------


def test_the_limit_per_collection_is_enforced_on_upload_and_move(client, alice, test_settings):
    test_settings.max_documents_per_collection = 1
    collection_id = new_collection(client, alice)
    upload(client, alice, "a.txt", "one", collection_id)

    full = upload(client, alice, "b.txt", "two", collection_id)
    assert full.status_code == 409 and "1 documents" in full.json()["detail"]
    outside = upload(client, alice, "b.txt", "two")  # Unsorted has no limit of its own
    assert outside.status_code == 201
    moved = client.patch(f"/documents/{outside.json()['document_id']}", json={"collection_id": collection_id}, headers=alice)
    assert moved.status_code == 409


def test_the_limit_per_user_is_enforced(client, alice, bob, test_settings):
    test_settings.max_documents_per_user = 1
    assert upload(client, alice, "a.txt", "one").status_code == 201
    second = upload(client, alice, "b.txt", "two")
    assert second.status_code == 409 and "limit of 1 documents" in second.json()["detail"]
    assert upload(client, bob, "b.txt", "two").status_code == 201  # counted per user


# ---------- duplicates ----------


def test_the_same_file_twice_is_refused_and_names_the_first_one(client, alice, bob, test_settings):
    first = upload(client, alice, "report.txt", "same words")
    again = upload(client, alice, "copy of report.txt", "same words")

    assert again.status_code == 409 and "report.txt" in again.json()["detail"]
    assert len(client.get("/documents", headers=alice).json()) == 1
    assert len([p for p in test_settings.upload_dir.rglob("*") if p.is_file()]) == 1
    assert upload(client, bob, "report.txt", "same words").status_code == 201  # per user

    client.delete(f"/documents/{first.json()['document_id']}", headers=alice)
    assert upload(client, alice, "report.txt", "same words").status_code == 201  # deleted copies do not count


def test_the_migration_reads_hashes_from_disk_and_tolerates_a_missing_file(client, alice, db_session, test_settings):
    upload(client, alice, "here.txt", "kept")
    upload(client, alice, "gone.txt", "lost")
    documents = {d.file_name: d for d in db_session.scalars(select(Document).where(Document.user_id == me(client, alice)))}
    (test_settings.upload_dir / documents["gone.txt"].file_path).unlink()
    expected = documents["here.txt"].file_hash
    db_session.execute(text("UPDATE documents SET file_hash = NULL"))  # rolled back after the test

    path = Path(__file__).parents[1] / "alembic/versions/0008_create_collections_and_file_hashes.py"
    spec = importlib.util.spec_from_file_location("migration_0008", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    migration.backfill_file_hashes(db_session.connection(), test_settings.upload_dir)

    db_session.expire_all()
    assert documents["here.txt"].file_hash == expected and len(expected) == 64
    assert documents["gone.txt"].file_hash is None


# ---------- safe deletion ----------


def test_a_shared_entity_stays_until_its_last_document_is_deleted(client, alice, db_session):
    user_id = me(client, alice)
    first = upload(client, alice, "a.txt", "Dr Amina Khan leads Solar Lab").json()["document_id"]
    second = upload(client, alice, "b.txt", "Solar Lab is busy").json()["document_id"]
    assert entities(db_session, user_id) == {"Solar Lab": 2, "Dr Amina Khan": 1}

    client.delete(f"/documents/{first}", headers=alice)
    db_session.expire_all()
    assert entities(db_session, user_id) == {"Solar Lab": 1}  # kept, one mention less
    assert db_session.scalars(select(GraphRelation).where(GraphRelation.user_id == user_id)).all() == []
    assert db_session.scalars(select(DocumentChunk).where(DocumentChunk.document_id == first)).all() == []
    for table in (GraphEntityChunk, GraphRelationChunk):
        assert db_session.execute(select(table.chunk_id).where(table.document_id == first)).all() == []

    client.delete(f"/documents/{second}", headers=alice)
    db_session.expire_all()
    assert db_session.scalars(select(GraphEntity).where(GraphEntity.user_id == user_id)).all() == []


def test_deleting_while_indexing_leaves_nothing_behind(client, alice, db_session, test_settings, monkeypatch):
    document_id = upload(client, alice, "a.txt", "Solar Lab. " * 40).json()["document_id"]
    user_id = me(client, alice)
    real = embeddings.build_model(test_settings)

    class DeletesMidway:
        def embed_documents(self, texts):
            client.delete(f"/documents/{document_id}", headers=alice)  # the user clicks Delete now
            return real.embed_documents(texts)

    monkeypatch.setattr(embeddings, "build_model", lambda settings: DeletesMidway())
    from contextlib import nullcontext

    index_document(document_id, lambda: nullcontext(db_session), test_settings)

    assert db_session.scalars(select(DocumentChunk).where(DocumentChunk.document_id == document_id)).all() == []
    assert db_session.scalars(select(GraphEntity).where(GraphEntity.user_id == user_id)).all() == []
    assert [p for p in test_settings.upload_dir.rglob("*") if p.is_file()] == []


def test_deleting_while_the_graph_is_being_built_leaves_nothing_behind(client, alice, db_session, test_settings, model):
    model.poison = "Okara"  # first build leaves one piece to do
    document_id = upload(client, alice, "a.txt", "Okara").json()["document_id"]
    user_id = me(client, alice)
    model.poison = None
    real = model.for_tier

    def deletes_midway(tier):
        bound = real(tier)

        class Bound:
            def invoke(self, messages):
                client.delete(f"/documents/{document_id}", headers=alice)
                return bound.invoke(messages)

        return Bound()

    model.for_tier = deletes_midway
    from contextlib import nullcontext

    graph_build.build_graph(document_id, lambda: nullcontext(db_session), test_settings, sleep=lambda s: None)

    assert db_session.scalars(select(GraphEntity).where(GraphEntity.user_id == user_id)).all() == []
    assert client.get("/documents", headers=alice).json() == []
