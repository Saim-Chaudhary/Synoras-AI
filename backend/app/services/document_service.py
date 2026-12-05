"""Uploading, listing and deleting documents (FR-14 to FR-16).

Every function takes the user's id and only touches that user's documents. Somebody else's
document is reported as "not found", exactly like one that does not exist (BR-1).
"""

import logging
import uuid
from pathlib import Path, PureWindowsPath
from typing import BinaryIO

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.document import FAILED, PROCESSING, Document
from app.workers.tasks import index_document_task

logger = logging.getLogger(__name__)

FILE_TYPES = {".pdf": "PDF", ".txt": "TXT", ".md": "MD"}
ACCEPTED = "Only PDF, TXT and Markdown (.md) files are accepted."
QUEUE_DOWN = "The indexing job could not be queued. Check that Redis is running, then press Re-index."


class DocumentError(Exception):
    """kind is one of: not_found, wrong_type, too_large, empty."""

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


def create_document(db: Session, user_id: int, file_name: str, stream: BinaryIO, settings: Settings) -> Document:
    """Check the file, save it under a random name, make the database row and queue indexing."""
    name = PureWindowsPath(file_name).name.replace("\x00", "").strip()  # drop any folder part
    suffix = Path(name).suffix.lower()
    file_type = FILE_TYPES.get(suffix)
    if file_type is None:
        raise DocumentError("wrong_type", ACCEPTED)
    data = _read_upload(stream, file_type, settings)

    # The name on disk is ours, never the user's, so a file name cannot point somewhere else.
    relative = f"{user_id}/{uuid.uuid4().hex}{suffix}"
    path = settings.upload_dir / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)

    document = Document(user_id=user_id, file_name=name[-200:], file_path=relative, file_type=file_type)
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
    """Remove the row (the database removes its chunks with it) and the file."""
    document = own_document(db, user_id, document_id)
    path = settings.upload_dir / document.file_path
    db.delete(document)
    db.commit()
    try:
        path.unlink(missing_ok=True)
    except OSError:  # Windows: the worker may still be reading it
        logger.warning("Could not delete the file %s", path)
