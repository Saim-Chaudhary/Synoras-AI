"""/projects/{id}/tracking: suggestions, accepted facts and the project state (decisions A74 to A76).

Every endpoint needs a login and goes through the project of the logged-in user (get_project), so
another user's project answers 404 exactly like a missing one.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.api.projects import get_project
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.project import Project
from app.schemas.tracking import (
    AcceptAllOut,
    AcceptBody,
    CheckOut,
    FactKind,
    FactOut,
    FactPage,
    FactUpdate,
    StateOut,
    SuggestionOut,
    SuggestionPage,
    SuggestionStatus,
    TrackingOut,
    TrackingUpdate,
)
from app.tracking import service, state
from app.tracking.service import TrackingError

router = APIRouter(prefix="/projects/{project_id}/tracking", tags=["project tracking"])

STATUS_FOR_KIND = {"not_found": 404, "conflict": 409, "invalid": 422, "limit": 429}
MAX_PAGE = 100


def http_error(error: TrackingError) -> HTTPException:
    return HTTPException(status_code=STATUS_FOR_KIND[error.kind], detail=error.message)


# ---------- overview and the switch ----------


@router.get("", response_model=TrackingOut)
def tracking_overview(project: Project = Depends(get_project), db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    """The switch, the number of waiting suggestions, and whether tracking is paused."""
    return service.overview(db, project, settings)


@router.patch("", response_model=TrackingOut)
def tracking_switch(
    body: TrackingUpdate,
    project: Project = Depends(get_project),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """"Use project tracking": off = no suggestions and no project state in the project's chats."""
    service.set_enabled(db, project, body.enabled, settings)
    return service.overview(db, project, settings)


# ---------- suggestions ----------


@router.get("/suggestions", response_model=SuggestionPage)
def list_suggestions(
    status: SuggestionStatus | None = Query(default="pending"),
    limit: int = Query(default=50, ge=1, le=MAX_PAGE),
    offset: int = Query(default=0, ge=0),
    project: Project = Depends(get_project),
    db: Session = Depends(get_db),
):
    items, total = service.list_suggestions(db, project, status, limit, offset)
    return SuggestionPage(items=items, total=total)


@router.post("/suggestions/accept-all", response_model=AcceptAllOut)
def accept_all(project: Project = Depends(get_project), db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    return service.accept_all(db, project, settings)


@router.post("/suggestions/{suggestion_id}/accept", response_model=SuggestionOut)
def accept_suggestion(
    suggestion_id: int,
    body: AcceptBody | None = None,
    project: Project = Depends(get_project),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Accept it, optionally with an edited sentence. A task change uses the same code as the board."""
    try:
        return service.accept(db, project, suggestion_id, settings, body.text if body else None)
    except TrackingError as error:
        raise http_error(error) from None


@router.post("/suggestions/{suggestion_id}/reject", response_model=SuggestionOut)
def reject_suggestion(suggestion_id: int, project: Project = Depends(get_project), db: Session = Depends(get_db)):
    try:
        return service.reject(db, project, suggestion_id)
    except TrackingError as error:
        raise http_error(error) from None


@router.post("/chats/{chat_id}/check", response_model=CheckOut, status_code=202)
def check_chat(
    chat_id: int,
    project: Project = Depends(get_project),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """"Check this chat for updates": read the chat now (it still counts toward the daily limit)."""
    try:
        return CheckOut(status=service.check_now(db, project, chat_id, settings))
    except TrackingError as error:
        raise http_error(error) from None


# ---------- facts ----------


@router.get("/facts", response_model=FactPage)
def list_facts(
    kind: FactKind | None = None,
    limit: int = Query(default=50, ge=1, le=MAX_PAGE),
    offset: int = Query(default=0, ge=0),
    project: Project = Depends(get_project),
    db: Session = Depends(get_db),
):
    items, total = service.list_facts(db, project, kind, limit, offset)
    return FactPage(items=items, total=total)


@router.patch("/facts/{fact_id}", response_model=FactOut)
def edit_fact(
    fact_id: int,
    body: FactUpdate,
    project: Project = Depends(get_project),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    try:
        return service.edit_fact(db, project, fact_id, body.text, settings)
    except TrackingError as error:
        raise http_error(error) from None


@router.delete("/facts/{fact_id}", status_code=204)
def delete_fact(
    fact_id: int,
    project: Project = Depends(get_project),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    try:
        service.delete_fact(db, project, fact_id, settings)
    except TrackingError as error:
        raise http_error(error) from None
    return Response(status_code=204)


# ---------- the state ----------


def _state_out(row) -> StateOut:
    sections = row.sections or {}
    return StateOut(
        built=sections.get("built", []),
        left=sections.get("left", []),
        decisions=sections.get("decisions", []),
        tech=sections.get("tech", []),
        method=row.method,
        generated_at=row.generated_at,
        refreshing=bool(row.pending),
    )


@router.get("/state", response_model=StateOut)
def get_state(project: Project = Depends(get_project), db: Session = Depends(get_db)):
    """The project state. It is made only from accepted items and the task board."""
    return _state_out(state.ensure_fresh(db, project))


@router.post("/state/refresh", response_model=StateOut)
def refresh_state(project: Project = Depends(get_project), db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    return _state_out(state.request(db, project, settings, force=True))
