"""Documents of a project (FR-14, FR-11): upload checks, separation from the personal knowledge base,
the project chat's scope, the graph, and deleting. Fake models and embeddings, real database."""

import io

import pytest
from sqlalchemy import func, select

from app.models.document import Document, DocumentChunk
from app.models.graph import GraphEntity
from app.routing.types import Tier
from tests.chat_helpers import MEDIUM, FakeChat, models, read_events, register_user  # noqa: F401

# the fake extraction model, fake embeddings and settings of the graph tests (some are automatic)
from tests.test_graph import SAMPLE_PDF, model, test_settings, waits  # noqa: F401

pytestmark = pytest.mark.integration

TEXT = b"Dr Amina Khan leads Solar Lab."


@pytest.fixture
def alice(client):
    return register_user(client, "alice@example.com", "Alice")


def new_project(client, headers, title="Solar") -> int:
    response = client.post("/projects", json={"title": title}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()["project_id"]


def put(client, headers, project_id, name="notes.txt", data=TEXT):
    return client.post(f"/projects/{project_id}/documents", files={"file": (name, io.BytesIO(data))}, headers=headers)


def personal(client, headers, name="mine.txt", data=TEXT):
    return client.post("/documents", files={"file": (name, io.BytesIO(data))}, headers=headers)


def ask(client, headers, chat_id, text=MEDIUM, **body):
    with client.stream("POST", f"/chats/{chat_id}/messages", json={"text": text, **body}, headers=headers) as response:
        if response.status_code != 200:
            response.read()
            return response.status_code, []
        return 200, read_events(response)


def event(events, name) -> dict | None:
    return next((data for found, data in events if found == name), None)


def project_chat(client, headers, project_id) -> int:
    return client.post(f"/projects/{project_id}/chats", headers=headers).json()["chat_id"]


def test_upload_index_and_graph(client, alice, db_session, test_settings):  # noqa: F811
    project_id = new_project(client, alice)
    response = put(client, alice, project_id)
    assert response.status_code == 201, response.text
    document_id = response.json()["document_id"]
    listed = client.get(f"/projects/{project_id}/documents", headers=alice).json()
    assert [(d["document_id"], d["status"], d["graph_status"]) for d in listed] == [(document_id, "Indexed", "Ready")]
    entities = db_session.scalars(select(GraphEntity)).all()
    assert entities and {e.project_id for e in entities} == {project_id}
    assert client.get("/documents", headers=alice).json() == []  # not in the personal knowledge base
    assert client.post("/documents/search", json={"query": "Solar Lab"}, headers=alice).json() == []
    assert client.get("/graph", headers=alice).json()["entities"] == []
    assert client.post(f"/documents/{document_id}/reindex", headers=alice).status_code == 200


def test_the_same_names_stay_separate_in_each_knowledge_base(client, alice, db_session):
    first, second = new_project(client, alice, "A"), new_project(client, alice, "B")
    assert personal(client, alice).status_code == 201
    assert put(client, alice, first).status_code == 201  # the same file is allowed in another base
    assert put(client, alice, second).status_code == 201
    rows = db_session.execute(
        select(GraphEntity.project_id, func.count()).where(GraphEntity.name == "Solar Lab").group_by(GraphEntity.project_id)
    ).all()
    assert sorted(rows, key=lambda r: r[0] or 0) == [(None, 1), (first, 1), (second, 1)]


@pytest.mark.parametrize("name,data,code", [
    ("a.exe", b"x", 415), ("a.txt", b"", 422), ("a.pdf", b"not a pdf", 415),
])
def test_upload_checks_are_the_same_as_for_personal_documents(client, alice, name, data, code):
    project_id = new_project(client, alice)
    response = put(client, alice, project_id, name, data)
    assert response.status_code == personal(client, alice, name, data).status_code
    assert response.status_code >= 400, code


def test_duplicates_and_limits(client, alice, test_settings):  # noqa: F811
    project_id = new_project(client, alice)
    assert put(client, alice, project_id).status_code == 201
    again = put(client, alice, project_id, "copy.txt")
    assert again.status_code == 409 and "notes.txt" in again.json()["detail"]
    test_settings.max_documents_per_collection = 1
    full = put(client, alice, project_id, "other.txt", b"another file")
    assert full.status_code >= 400 and "full" in full.json()["detail"]
    test_settings.max_documents_per_collection, test_settings.max_documents_per_user = 50, 1
    assert "limit" in put(client, alice, project_id, "third.txt", b"third file").json()["detail"]


def test_only_the_owner(client, alice):
    bob = register_user(client, "bob@example.com", "Bob")
    project_id = new_project(client, alice)
    document_id = put(client, alice, project_id).json()["document_id"]
    assert put(client, bob, project_id, "b.txt", b"bob").status_code == 404
    assert client.get(f"/projects/{project_id}/documents", headers=bob).status_code == 404
    assert client.get(f"/documents/{document_id}", headers=bob).status_code == 404
    assert client.delete(f"/documents/{document_id}", headers=bob).status_code == 404


def test_a_project_document_cannot_be_moved_into_a_collection(client, alice):
    project_id = new_project(client, alice)
    document_id = put(client, alice, project_id).json()["document_id"]
    collection = client.post("/collections", json={"name": "Mine"}, headers=alice).json()["collection_id"]
    response = client.patch(f"/documents/{document_id}", json={"collection_id": collection}, headers=alice)
    assert response.status_code == 415, response.text


def test_a_project_chat_reads_the_project_documents(client, alice, models):  # noqa: F811
    models[Tier.SMALL_CLOUD] = fake = FakeChat(replies=(("It is led by Dr Khan [1].",),))
    personal(client, alice, "private.txt", b"The personal secret plan about Okara.")
    project_id = new_project(client, alice)
    put(client, alice, project_id)
    chat_id = project_chat(client, alice, project_id)

    status, events = ask(client, alice, chat_id, use_knowledge=True)
    assert status == 200
    assert event(events, "retrieval_started")["knowledge_base"] == "project"
    assert [c["file_name"] for c in event(events, "chunks_collected")["chunks"]] == ["notes.txt"]
    prompt = fake.stream_calls[0][0]["content"]
    assert "uploaded to this project" in prompt and "Okara" not in prompt

    # chosen on purpose: the personal knowledge base instead
    status, events = ask(client, alice, chat_id, scope={"mode": "all"})
    assert [c["file_name"] for c in event(events, "chunks_collected")["chunks"]] == ["private.txt"]


def test_project_documents_never_reach_other_chats(client, alice, models):  # noqa: F811
    models[Tier.SMALL_CLOUD] = fake = FakeChat()
    first, second = new_project(client, alice, "A"), new_project(client, alice, "B")
    put(client, alice, first)
    for chat_id in (client.post("/chats", headers=alice).json()["chat_id"], project_chat(client, alice, second)):
        status, events = ask(client, alice, chat_id, use_knowledge=True)
        assert status == 200 and event(events, "chunks_collected")["chunks"] == []
        assert "Amina" not in fake.stream_calls[-1][0]["content"]
    plain = client.post("/chats", headers=alice).json()["chat_id"]
    assert ask(client, alice, plain, scope={"mode": "project"})[0] == 422


def test_deleting_one_document_and_the_whole_project(client, alice, db_session, test_settings):  # noqa: F811
    project_id = new_project(client, alice)
    first = put(client, alice, project_id).json()["document_id"]
    put(client, alice, project_id, "solar.pdf", SAMPLE_PDF)
    files = lambda: [p for p in test_settings.upload_dir.rglob("*") if p.is_file()]  # noqa: E731
    assert len(files()) == 2
    assert client.delete(f"/documents/{first}", headers=alice).status_code == 204
    assert len(files()) == 1

    assert client.delete(f"/projects/{project_id}", headers=alice).status_code == 204
    assert files() == []
    for table in (Document, DocumentChunk, GraphEntity):
        assert db_session.scalar(select(func.count()).select_from(table)) == 0, table.__name__


def test_a_project_without_documents_is_answered_without_retrieval(client, alice, models):  # noqa: F811
    models[Tier.SMALL_CLOUD] = FakeChat()
    chat_id = project_chat(client, alice, new_project(client, alice))
    status, events = ask(client, alice, chat_id, scope={"mode": "project"})
    assert status == 200 and event(events, "retrieval_started") is None
