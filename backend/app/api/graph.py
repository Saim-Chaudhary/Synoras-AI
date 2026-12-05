"""/graph: the knowledge graph for the screens (SRS FR-28, decisions A43). Needs a login (BR-27)."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.user import User
from app.schemas.graph import (
    EntityDetail,
    EntityMatch,
    FocusGraph,
    FocusRequest,
    GraphHealthReport,
    Removed,
    UserGraph,
)
from app.services import graph_service
from app.services.graph_service import GraphError, Scope

router = APIRouter(prefix="/graph", tags=["graph"])


def _not_found(error: GraphError) -> HTTPException:
    return HTTPException(status_code=404, detail=str(error))


def get_scope(
    collection_id: int | None = Query(default=None, description="Only documents of this collection"),
    unsorted: bool = Query(default=False, description="Only documents that are in no collection"),
    document_id: list[int] = Query(default=[], max_length=200, description="Only these documents (repeat it)"),
) -> Scope:
    return Scope(collection_id, unsorted, tuple(document_id))


@router.get("", response_model=UserGraph)
def graph_view(
    scope: Scope = Depends(get_scope),
    entity_type: list[str] = Query(default=[], max_length=20),
    search: str = Query(default="", max_length=200, description="Show the neighbourhood of matching names"),
    entity_id: int | None = Query(default=None, description="Show the neighbourhood of this entity"),
    depth: int = Query(default=1, ge=1, le=3),
    max_nodes: int | None = Query(default=None, ge=1, description="Cut to the server's cap"),
    limit: int | None = Query(default=None, ge=1, description="Old name of max_nodes"),
    min_connections: int = Query(default=0, ge=0, le=100),
    include_documents: bool = False,
    include_unconnected: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    try:
        return graph_service.graph_view(
            db,
            user.user_id,
            settings,
            scope=scope,
            types=tuple(entity_type),
            search=search,
            focus=entity_id,
            depth=depth,
            max_nodes=max_nodes or limit,
            min_connections=min_connections,
            include_documents=include_documents,
            include_unconnected=include_unconnected,
        )
    except GraphError as error:
        raise _not_found(error) from None


@router.get("/search", response_model=list[EntityMatch])
def search_entities(
    q: str = Query(max_length=100),
    limit: int = Query(default=8, ge=1, le=20),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Autocomplete for entity names."""
    return graph_service.search_entities(db, user.user_id, q, limit)


@router.get("/health", response_model=GraphHealthReport)
def health(
    duplicates: bool = Query(default=True, description="false = skip the slow search for duplicates"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    return graph_service.graph_health(db, user.user_id, settings, duplicates)


@router.delete("/unconnected", response_model=Removed)
def delete_unconnected(
    scope: Scope = Depends(get_scope), user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """Delete entities that have no relation at all."""
    try:
        return {"removed": graph_service.delete_unconnected(db, user.user_id, scope)}
    except GraphError as error:
        raise _not_found(error) from None


@router.post("/focus", response_model=FocusGraph)
def focus(
    body: FocusRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """The small connected piece around given entities and chunks."""
    return graph_service.focus_graph(db, user.user_id, body.entity_ids, body.chunk_ids, settings)


@router.get("/answers/{message_id}", response_model=FocusGraph)
def answer_graph(
    message_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """What one saved knowledge base answer used."""
    try:
        return graph_service.answer_graph(db, user.user_id, message_id, settings)
    except GraphError as error:
        raise _not_found(error) from None


@router.get("/entities/{entity_id}", response_model=EntityDetail)
def one_entity(entity_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    entity = graph_service.entity_detail(db, user.user_id, entity_id)
    if entity is None:
        raise HTTPException(status_code=404, detail="Entity not found")
    return entity
