"""/documents: the personal knowledge base (SRS FR-14 to FR-16).

Every endpoint needs a login and only sees the user's own documents (BR-1).
"""

from fastapi import APIRouter, Depends, Form, HTTPException, Response, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.document import Document
from app.models.user import User
from app.rag.embeddings import EmbeddingError
from app.rag.search import search_chunks
from app.schemas.document import DocumentGraph, DocumentMove, DocumentOut, Passage, SearchHit, SearchRequest
from app.services import collection_service, document_service
from app.services.document_service import DocumentError

router = APIRouter(prefix="/documents", tags=["documents"])

STATUS_FOR_KIND = {"not_found": 404, "wrong_type": 415, "too_large": 413, "empty": 422, "not_ready": 409, "duplicate": 409, "limit": 409}


def http_error(error: DocumentError) -> HTTPException:
    return HTTPException(status_code=STATUS_FOR_KIND[error.kind], detail=error.message)


def with_counts(db: Session, documents: list[Document]) -> list[DocumentOut]:
    counts = document_service.graph_counts(db, [d.document_id for d in documents])
    return [DocumentOut.model_validate(d).model_copy(update=counts[d.document_id]) for d in documents]


@router.post("", response_model=DocumentOut, status_code=201)
def upload_document(
    file: UploadFile,
    collection_id: int | None = Form(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Upload a PDF, TXT or Markdown file. It is indexed in the background (status Processing)."""
    try:
        document = document_service.create_document(
            db, user.user_id, file.filename or "", file.file, settings, collection_id
        )
        return with_counts(db, [document])[0]
    except DocumentError as error:
        raise http_error(error) from None


@router.get("", response_model=list[DocumentOut])
def list_documents(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return with_counts(db, document_service.list_documents(db, user.user_id))


@router.post("/search", response_model=list[SearchHit])
def search_documents(
    body: SearchRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """The pieces of your own documents closest to the words (no model writes an answer)."""
    try:
        return search_chunks(db, user.user_id, body.query, body.top_k, settings)
    except EmbeddingError as error:
        raise HTTPException(status_code=503, detail=str(error)) from None


@router.get("/chunks/{chunk_id}", response_model=Passage)
def passage(chunk_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The text of one source of an answer (its [n])."""
    try:
        return document_service.own_passage(db, user.user_id, chunk_id)
    except DocumentError as error:
        raise http_error(error) from None


@router.get("/{document_id}", response_model=DocumentOut)
def document_status(document_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return with_counts(db, [document_service.own_document(db, user.user_id, document_id)])[0]
    except DocumentError as error:
        raise http_error(error) from None


@router.post("/{document_id}/reindex", response_model=DocumentOut)
def reindex_document(document_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        document = document_service.own_document(db, user.user_id, document_id)
    except DocumentError as error:
        raise http_error(error) from None
    return with_counts(db, [document_service.queue_indexing(db, document)])[0]


@router.get("/{document_id}/graph", response_model=DocumentGraph)
def document_graph(document_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The entities and relations found in one document."""
    try:
        entities, relations = document_service.document_graph(db, user.user_id, document_id)
    except DocumentError as error:
        raise http_error(error) from None
    return {"entities": entities, "relations": relations}


@router.post("/{document_id}/graph", response_model=DocumentOut)
def build_document_graph(document_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Build the knowledge graph, or continue where it stopped."""
    try:
        return with_counts(db, [document_service.start_graph(db, user.user_id, document_id)])[0]
    except DocumentError as error:
        raise http_error(error) from None


@router.patch("/{document_id}", response_model=DocumentOut)
def move_document(
    document_id: int,
    body: DocumentMove,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Move the document to a collection, or to Unsorted (collection_id null)."""
    try:
        document = collection_service.move_document(db, user.user_id, document_id, body.collection_id, settings)
    except DocumentError as error:
        raise http_error(error) from None
    return with_counts(db, [document])[0]


@router.post("/{document_id}/rebuild-graph", response_model=DocumentOut)
def rebuild_document_graph(document_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Read the document again for its graph. The old graph is kept until the new one is ready."""
    try:
        return with_counts(db, [document_service.rebuild_graph(db, user.user_id, document_id)])[0]
    except DocumentError as error:
        raise http_error(error) from None


@router.delete("/{document_id}", status_code=204)
def delete_document(
    document_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    try:
        document_service.delete_document(db, user.user_id, document_id, settings)
    except DocumentError as error:
        raise http_error(error) from None
    return Response(status_code=204)
