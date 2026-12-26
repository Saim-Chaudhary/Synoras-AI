"""Collections: grouping documents, with limits (decisions A41).

Every function takes the user's id and only touches that user's collections and documents.
Somebody else's id is reported as "not found", exactly like one that does not exist.
"""

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.locks import lock_knowledge_base
from app.models.collection import Collection
from app.models.document import FAILED, INDEXED, Document
from app.models.graph import GraphEntityChunk, GraphRelationChunk
from app.services import document_service
from app.services.document_service import DocumentError

DUPLICATE_NAME = "You already have a collection with this name. Please use a different name."


def own_collection(db: Session, user_id: int, collection_id: int) -> Collection:
    collection = db.scalar(
        select(Collection).where(Collection.collection_id == collection_id, Collection.user_id == user_id)
    )
    if collection is None:
        raise DocumentError("not_found", "Collection not found")
    return collection


def _save(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError:  # the unique index on (user, lower(name))
        db.rollback()
        raise DocumentError("duplicate", DUPLICATE_NAME) from None


def create_collection(db: Session, user_id: int, name: str, description: str) -> Collection:
    collection = Collection(user_id=user_id, name=name, description=description)
    db.add(collection)
    _save(db)
    db.refresh(collection)
    return collection


def update_collection(db: Session, user_id: int, collection_id: int, changes: dict) -> Collection:
    collection = own_collection(db, user_id, collection_id)
    for field, value in changes.items():
        setattr(collection, field, value)
    _save(db)
    db.refresh(collection)
    return collection


def _summary(db: Session, user_id: int, collection_id: int | None) -> dict:
    """Document counts and graph health of one collection (None = Unsorted)."""
    where = (
        Document.user_id == user_id,
        Document.project_id.is_(None),
        Document.collection_id.is_(None) if collection_id is None else Document.collection_id == collection_id,
    )
    rows = db.execute(select(Document.status, Document.graph_status).where(*where)).all()
    ids = select(Document.document_id).where(*where)
    entities = db.scalar(
        select(func.count(GraphEntityChunk.entity_id.distinct())).where(GraphEntityChunk.document_id.in_(ids))
    )
    relations = db.scalar(
        select(func.count(GraphRelationChunk.relation_id.distinct())).where(GraphRelationChunk.document_id.in_(ids))
    )
    failed = sum(1 for status, graph in rows if status == FAILED or graph == "Failed")
    ready = sum(1 for status, graph in rows if status == INDEXED and graph == "Ready")
    working = sum(1 for status, graph in rows if status == "Processing" or graph in ("Pending", "Extracting"))
    return {
        "document_count": len(rows),
        "graph": {"ready": ready, "working": working, "failed": failed, "entities": entities, "relations": relations},
    }


def list_collections(db: Session, user_id: int, settings: Settings) -> dict:
    collections = db.scalars(
        select(Collection).where(Collection.user_id == user_id).order_by(func.lower(Collection.name))
    ).all()
    return {
        "collections": [
            {
                "collection_id": c.collection_id,
                "name": c.name,
                "description": c.description,
                "created_at": c.created_at,
                **_summary(db, user_id, c.collection_id),
            }
            for c in collections
        ],
        "unsorted": _summary(db, user_id, None),
        "total_documents": document_service.count_documents(db, user_id),
        "max_documents": settings.max_documents_per_user,
        "max_per_collection": settings.max_documents_per_collection,
        "max_upload_mb": settings.max_upload_mb,
    }


def move_document(db: Session, user_id: int, document_id: int, collection_id: int | None, settings: Settings) -> Document:
    """Put a document in a collection, or in none (Unsorted)."""
    lock_knowledge_base(db, user_id)
    document = document_service.own_document(db, user_id, document_id)
    if document.project_id is not None:
        raise document_service.DocumentError("wrong_type", "A project document stays in its project.")
    if collection_id is not None and collection_id != document.collection_id:
        own_collection(db, user_id, collection_id)
        document_service.check_room_in_collection(db, user_id, collection_id, settings)
    document.collection_id = collection_id
    db.commit()
    db.refresh(document)
    return document


def delete_collection(db: Session, user_id: int, collection_id: int, delete_documents: bool, settings: Settings) -> None:
    """Delete the collection. Its documents are either deleted too (files, chunks and the graph
    entries only they support) or left in Unsorted."""
    collection = own_collection(db, user_id, collection_id)
    if delete_documents:
        for document_id in db.scalars(select(Document.document_id).where(Document.collection_id == collection_id)).all():
            document_service.delete_document(db, user_id, document_id, settings)
    db.delete(collection)  # the database empties collection_id of any document left (SET NULL)
    db.commit()


def rebuild_collection(db: Session, user_id: int, collection_id: int) -> int:
    """Queue a graph rebuild for every document of the collection that can have one."""
    own_collection(db, user_id, collection_id)
    ids = db.scalars(
        select(Document.document_id).where(
            Document.collection_id == collection_id,
            Document.status == INDEXED,
            Document.graph_status.is_distinct_from("Pending"),
            Document.graph_status.is_distinct_from("Extracting"),
        )
    ).all()
    for document_id in ids:
        document_service.rebuild_graph(db, user_id, document_id)
    return len(ids)
