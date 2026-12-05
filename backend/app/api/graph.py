"""/graph: the user's knowledge graph for the graph panel (SRS FR-28). Needs a login (BR-27)."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.document import GraphNode, UserGraph
from app.services import graph_service

router = APIRouter(prefix="/graph", tags=["graph"])


@router.get("", response_model=UserGraph)
def my_graph(
    limit: int = Query(default=150, ge=1, le=500, description="Most connected entities first (PER-13)"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return graph_service.user_graph(db, user.user_id, limit)


@router.get("/entities/{entity_id}", response_model=GraphNode)
def one_entity(entity_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    entity = graph_service.entity_detail(db, user.user_id, entity_id)
    if entity is None:
        raise HTTPException(status_code=404, detail="Entity not found")
    return entity
