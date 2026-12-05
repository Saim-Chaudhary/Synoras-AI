"""/documents: the personal knowledge base (SRS FR-14 to FR-16).

Every endpoint needs a login and only sees the user's own documents (BR-1).
"""

from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.user import User
from app.schemas.document import DocumentOut
from app.services import document_service
from app.services.document_service import DocumentError

router = APIRouter(prefix="/documents", tags=["documents"])

STATUS_FOR_KIND = {"not_found": 404, "wrong_type": 415, "too_large": 413, "empty": 422}


def http_error(error: DocumentError) -> HTTPException:
    return HTTPException(status_code=STATUS_FOR_KIND[error.kind], detail=error.message)


@router.post("", response_model=DocumentOut, status_code=201)
def upload_document(
    file: UploadFile,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Upload a PDF, TXT or Markdown file. It is indexed in the background (status Processing)."""
    try:
        return document_service.create_document(db, user.user_id, file.filename or "", file.file, settings)
    except DocumentError as error:
        raise http_error(error) from None


@router.get("", response_model=list[DocumentOut])
def list_documents(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return document_service.list_documents(db, user.user_id)


@router.get("/{document_id}", response_model=DocumentOut)
def document_status(document_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return document_service.own_document(db, user.user_id, document_id)
    except DocumentError as error:
        raise http_error(error) from None


@router.post("/{document_id}/reindex", response_model=DocumentOut)
def reindex_document(document_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        document = document_service.own_document(db, user.user_id, document_id)
    except DocumentError as error:
        raise http_error(error) from None
    return document_service.queue_indexing(db, document)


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
