"""/collections: groups of documents. Every endpoint needs a login and only sees your own (BR-1)."""

from typing import Literal

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.api.documents import http_error
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.user import User
from app.schemas.collection import CollectionCreate, CollectionList, CollectionOut, CollectionUpdate
from app.services import collection_service
from app.services.document_service import DocumentError

router = APIRouter(prefix="/collections", tags=["collections"])


@router.get("", response_model=CollectionList)
def list_collections(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """My collections with document counts and graph health, "Unsorted", and the limits."""
    return collection_service.list_collections(db, user.user_id, settings)


@router.post("", response_model=CollectionOut, status_code=201)
def create_collection(body: CollectionCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return collection_service.create_collection(db, user.user_id, body.name, body.description)
    except DocumentError as error:
        raise http_error(error) from None


@router.patch("/{collection_id}", response_model=CollectionOut)
def update_collection(
    collection_id: int,
    body: CollectionUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        changes = body.model_dump(exclude_none=True)
        return collection_service.update_collection(db, user.user_id, collection_id, changes)
    except DocumentError as error:
        raise http_error(error) from None


@router.post("/{collection_id}/rebuild-graph")
def rebuild_collection_graph(collection_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Rebuild the graph of every indexed document in the collection."""
    try:
        return {"queued": collection_service.rebuild_collection(db, user.user_id, collection_id)}
    except DocumentError as error:
        raise http_error(error) from None


@router.delete("/{collection_id}", status_code=204)
def delete_collection(
    collection_id: int,
    documents: Literal["delete", "keep"] = Query(
        description="delete = remove its documents too; keep = move them to Unsorted. Required: no default."
    ),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    try:
        collection_service.delete_collection(db, user.user_id, collection_id, documents == "delete", settings)
    except DocumentError as error:
        raise http_error(error) from None
    return Response(status_code=204)
