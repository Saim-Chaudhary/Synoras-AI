"""Uploading, listing and deleting documents (FR-14 to FR-16).

Every function takes the user's id and only touches that user's documents. Somebody else's
document is reported as "not found", exactly like one that does not exist (BR-1).
"""

import hashlib
import logging
import uuid
from pathlib import Path, PureWindowsPath
from typing import BinaryIO

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.locks import lock_knowledge_base
from app.models.collection import Collection
from app.models.document import FAILED, INDEXED, PROCESSING, Document, DocumentChunk
from app.models.graph import GraphEntity, GraphEntityChunk, GraphRelation, GraphRelationChunk
from app.rag.graph_quality import update_importance
from app.rag.graph_store import affected_entities, refresh_descriptions, remove_unsupported
from app.workers import tasks
from app.workers.tasks import index_document_task

logger = logging.getLogger(__name__)

FILE_TYPES = {".pdf": "PDF", ".txt": "TXT", ".md": "MD"}
ACCEPTED = "Only PDF, TXT and Markdown (.md) files are accepted."
QUEUE_DOWN = "The indexing job could not be queued. Check that Redis is running, then press Re-index."


class DocumentError(Exception):
    """kind is one of: not_found, wrong_type, too_large, empty, not_ready, duplicate, limit."""

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind
        self.message = message


def own_document(db: Session, user_id: int, document_id: int) -> Document:
    document = db.scalar(
        select(Document).where(Document.document_id == document_id, Document.user_id == user_id)
    )
    if document is None:
        raise DocumentError("not_found", "Document not found")
    return document


def list_documents(db: Session, user_id: int) -> list[Document]:
    """The personal knowledge base, newest first."""
    return list(
        db.scalars(
            select(Document)
            .where(Document.user_id == user_id, Document.project_id.is_(None))
            .order_by(Document.document_id.desc())
        )
    )


def list_project_documents(db: Session, user_id: int, project_id: int) -> list[Document]:
    return list(
        db.scalars(
            select(Document)
            .where(Document.user_id == user_id, Document.project_id == project_id)
            .order_by(Document.document_id.desc())
        )
    )


def has_indexed_documents(db: Session, project_id: int) -> bool:
    """The caller has already checked that the project is the user's."""
    found = select(Document.document_id).where(Document.project_id == project_id, Document.status == INDEXED)
    return db.scalar(found.limit(1)) is not None


def _read_upload(stream: BinaryIO, file_type: str, settings: Settings) -> bytes:
    limit = settings.max_upload_mb * 1024 * 1024
    data = stream.read(limit + 1)  # one byte more than allowed is enough to know it is too big
    if len(data) > limit:
        raise DocumentError("too_large", f"The file is too large. The limit is {settings.max_upload_mb} MB.")
    if not data:
        raise DocumentError("empty", "The file is empty.")
    # Look inside, not only at the name: a renamed picture or program is rejected here.
    looks_right = b"%PDF-" in data[:1024] if file_type == "PDF" else b"\x00" not in data
    if not looks_right:
        raise DocumentError("wrong_type", f"This is not a real {file_type} file. {ACCEPTED}")
    return data


def count_documents(db: Session, user_id: int) -> int:
    return db.scalar(select(func.count()).select_from(Document).where(Document.user_id == user_id))


def check_room_in_collection(db: Session, user_id: int, collection_id: int, settings: Settings) -> None:
    held = db.scalar(
        select(func.count())
        .select_from(Document)
        .where(Document.user_id == user_id, Document.collection_id == collection_id)
    )
    limit = settings.max_documents_per_collection
    if held >= limit:
        raise DocumentError(
            "limit", f"This collection is full ({limit} documents). Remove one or choose another collection."
        )


def _check_new_document(
    db: Session, user_id: int, digest: str, collection_id: int | None, project_id: int | None, settings: Settings
) -> None:
    """Refuse a file the user already has, and anything over a limit. Call with the lock held."""
    # the same file may be in the personal knowledge base and in a project: they are separate
    same_base = Document.project_id.is_not_distinct_from(project_id)
    existing = db.scalar(
        select(Document.file_name)
        .where(Document.user_id == user_id, same_base, Document.file_hash == digest)
        .limit(1)
    )
    if existing is not None:
        where = "here" if project_id is not None else "already"
        raise DocumentError("duplicate", f'You {where} uploaded this file, as "{existing}".')
    if count_documents(db, user_id) >= settings.max_documents_per_user:
        raise DocumentError(
            "limit",
            f"You reached the limit of {settings.max_documents_per_user} documents. Delete some to upload more.",
        )
    if collection_id is not None:
        owned = db.scalar(
            select(Collection.collection_id).where(
                Collection.collection_id == collection_id, Collection.user_id == user_id
            )
        )
        if owned is None:
            raise DocumentError("not_found", "Collection not found")
        check_room_in_collection(db, user_id, collection_id, settings)
    if project_id is not None:
        held = db.scalar(select(func.count()).select_from(Document).where(Document.user_id == user_id, same_base))
        limit = settings.max_documents_per_collection
        if held >= limit:
            raise DocumentError("limit", f"This project is full ({limit} documents). Remove one first.")


def create_document(
    db: Session,
    user_id: int,
    file_name: str,
    stream: BinaryIO,
    settings: Settings,
    collection_id: int | None = None,
    project_id: int | None = None,
) -> Document:
    """Check the file, save it under a random name, make the database row and queue indexing.
    `project_id` must already be checked to be the user's project."""
    name = PureWindowsPath(file_name).name.replace("\x00", "").strip()  # drop any folder part
    suffix = Path(name).suffix.lower()
    file_type = FILE_TYPES.get(suffix)
    if file_type is None:
        raise DocumentError("wrong_type", ACCEPTED)
    data = _read_upload(stream, file_type, settings)
    digest = hashlib.sha256(data).hexdigest()
    lock_knowledge_base(db, user_id)  # so two uploads at once cannot both pass the checks
    _check_new_document(db, user_id, digest, collection_id, project_id, settings)

    # The name on disk is ours, never the user's, so a file name cannot point somewhere else.
    relative = f"{user_id}/{uuid.uuid4().hex}{suffix}"
    path = settings.upload_dir / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)

    document = Document(
        user_id=user_id,
        file_name=name[-200:],
        file_path=relative,
        file_type=file_type,
        file_hash=digest,
        collection_id=collection_id,
        project_id=project_id,
    )
    try:
        db.add(document)
        db.commit()
    except Exception:
        path.unlink(missing_ok=True)
        raise
    return queue_indexing(db, document)


def queue_indexing(db: Session, document: Document) -> Document:
    document.status = PROCESSING
    document.failure_reason = None
    document.chunk_count = 0
    document.embedded_count = 0
    document.graph_status = None
    document.graph_error = None
    db.commit()
    try:
        index_document_task.apply_async(args=[document.document_id], retry=False)
    except Exception:
        logger.exception("Could not queue indexing of document %s", document.document_id)
        document.status = FAILED
        document.failure_reason = QUEUE_DOWN
        db.commit()
    db.refresh(document)
    return document


def delete_document(db: Session, user_id: int, document_id: int, settings: Settings) -> None:
    """Remove the row (the database removes its chunks and graph links with it), then the entities
    and relations no other document supports, then the file."""
    lock_knowledge_base(db, user_id)  # not while the graph job is saving links
    document = own_document(db, user_id, document_id)
    path = settings.upload_dir / document.file_path
    touched = affected_entities(db, document_id)
    db.delete(document)
    db.flush()
    remove_unsupported(db, user_id)  # graph entries no other document supports (FR-16)
    refresh_descriptions(db, touched)  # no words of the deleted document stay behind
    update_importance(db, user_id)
    db.commit()
    try:
        path.unlink(missing_ok=True)
    except OSError:  # Windows: the worker may still be reading it
        logger.warning("Could not delete the file %s", path)


# ---------- the knowledge graph of a document ----------


def start_graph(db: Session, user_id: int, document_id: int) -> Document:
    """Build the graph, or continue it: chunks that are already done are not read again."""
    document = own_document(db, user_id, document_id)
    if document.status != INDEXED:
        raise DocumentError("not_ready", "The document is not indexed yet.")
    tasks.queue_graph(document_id, tasks.get_session_factory())
    db.refresh(document)
    return document


def graph_counts(db: Session, document_ids: list[int]) -> dict[int, dict[str, int]]:
    """Per document: entities, relations, and chunks already read."""
    counts = {i: {"entity_count": 0, "relation_count": 0, "extracted_count": 0, "rebuilding": False} for i in document_ids}
    for key, column, table in (
        ("entity_count", GraphEntityChunk.entity_id, GraphEntityChunk),
        ("relation_count", GraphRelationChunk.relation_id, GraphRelationChunk),
    ):
        rows = db.execute(
            select(table.document_id, func.count(column.distinct()))
            .where(table.document_id.in_(document_ids))
            .group_by(table.document_id)
        )
        for document_id, number in rows:
            counts[document_id][key] = number
    rows = db.execute(
        select(DocumentChunk.document_id, func.count())
        .where(DocumentChunk.document_id.in_(document_ids), DocumentChunk.extracted_at.is_not(None))
        .group_by(DocumentChunk.document_id)
    )
    for document_id, number in rows:
        counts[document_id]["extracted_count"] = number

    # A rebuild: the graph is being built although every chunk was read before. Its progress is
    # the number of new results waiting to be swapped in, not the old graph's pieces.
    rows = db.execute(
        select(
            Document.document_id,
            func.count(DocumentChunk.chunk_id),
            func.count(DocumentChunk.extracted_at),
            func.count(DocumentChunk.pending_extraction),
        )
        .join(DocumentChunk, DocumentChunk.document_id == Document.document_id)
        .where(Document.document_id.in_(document_ids), Document.graph_status.in_(("Pending", "Extracting")))
        .group_by(Document.document_id)
    )
    for document_id, total, extracted, waiting in rows:
        if total and extracted == total:
            counts[document_id]["rebuilding"] = True
            counts[document_id]["extracted_count"] = waiting
    return counts


def document_graph(db: Session, user_id: int, document_id: int) -> tuple[list[GraphEntity], list[GraphRelation]]:
    """The entities and relations found in one document."""
    own_document(db, user_id, document_id)
    entities = db.scalars(
        select(GraphEntity)
        .where(
            GraphEntity.user_id == user_id,
            GraphEntity.entity_id.in_(
                select(GraphEntityChunk.entity_id).where(GraphEntityChunk.document_id == document_id)
            ),
        )
        .order_by(GraphEntity.entity_type, GraphEntity.name)
    ).all()
    relations = db.scalars(
        select(GraphRelation)
        .where(
            GraphRelation.user_id == user_id,
            GraphRelation.relation_id.in_(
                select(GraphRelationChunk.relation_id).where(GraphRelationChunk.document_id == document_id)
            ),
        )
        .order_by(GraphRelation.relation_id)
    ).all()
    return list(entities), list(relations)


def rebuild_graph(db: Session, user_id: int, document_id: int) -> Document:
    """Extract the document again. The old graph stays in use until the new one is complete."""
    document = own_document(db, user_id, document_id)
    if document.status != INDEXED:
        raise DocumentError("not_ready", "The document is not indexed yet.")
    if document.graph_status in ("Pending", "Extracting"):
        raise DocumentError("not_ready", "The graph of this document is already being built.")
    # a graph that never finished has nothing to protect: continue it normally
    tasks.queue_graph(document_id, tasks.get_session_factory(), rebuild=document.graph_status == "Ready")
    db.refresh(document)
    return document


def own_passage(db: Session, user_id: int, chunk_id: int) -> dict:
    row = db.execute(
        select(DocumentChunk, Document.file_name)
        .join(Document, Document.document_id == DocumentChunk.document_id)
        .where(DocumentChunk.chunk_id == chunk_id, Document.user_id == user_id)
    ).first()
    if row is None:  # deleted or re-indexed since the answer was written, or not yours
        raise DocumentError("not_found", "This source is no longer available.")
    chunk, file_name = row
    return {"chunk_id": chunk.chunk_id, "file_name": file_name, "page_no": chunk.page_no, "text": chunk.text}
