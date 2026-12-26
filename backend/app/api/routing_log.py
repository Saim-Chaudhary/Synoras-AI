"""/routing: the user's own routing and cost log (SRS FR-23, BR-23, BR-24)."""

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import Settings, get_settings
from app.db.session import get_db, get_session_factory
from app.models.chat import Chat
from app.models.project import Project
from app.models.user import User
from app.routing import log
from app.schemas.routing_log import LogPage, Summary

router = APIRouter(prefix="/routing", tags=["routing log"])


def get_filters(
    chat_id: int | None = None,
    project_id: int | None = None,
    date_from: date | None = Query(default=None, alias="from"),
    date_to: date | None = Query(default=None, alias="to"),
    tz_offset: int = Query(default=0, ge=-840, le=840),
    complexity: Literal["Low", "Medium", "High"] | None = None,
    model: str | None = Query(default=None, max_length=100),
    source: Literal["reply", "task_step", "web_search"] | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> log.Filters:
    """The filters of every /routing request. Somebody else's chat or project is "not found"."""
    if chat_id is not None and db.scalar(
        select(Chat.chat_id).where(Chat.chat_id == chat_id, Chat.user_id == user.user_id)
    ) is None:
        raise HTTPException(status_code=404, detail="Chat not found")
    if project_id is not None and db.scalar(
        select(Project.project_id).where(Project.project_id == project_id, Project.user_id == user.user_id)
    ) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return log.Filters(chat_id, project_id, date_from, date_to, tz_offset, complexity, model, source)


@router.get("/log", response_model=LogPage)
def routing_log(
    sort: Literal["time", "cost", "duration"] = "time",
    order: Literal["asc", "desc"] = "desc",
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    filters: log.Filters = Depends(get_filters),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    total, items = log.rows(db, user.user_id, settings, filters, sort=sort, order=order, limit=limit, offset=offset)
    return {"total": total, "limit": limit, "offset": offset, "items": items}


@router.get("/summary", response_model=Summary)
def routing_summary(
    filters: log.Filters = Depends(get_filters),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    return log.summary(db, user.user_id, settings, filters)


@router.get("/models", response_model=list[str])
def routing_models(
    user: User = Depends(get_current_user), db: Session = Depends(get_db), settings: Settings = Depends(get_settings)
):
    """The models that appear in your log, for the filter."""
    return log.models(db, user.user_id, settings)


@router.get("/log.csv")
def routing_log_csv(
    filters: log.Filters = Depends(get_filters),
    user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    session_factory=Depends(get_session_factory),
) -> StreamingResponse:
    user_id = user.user_id

    def stream():
        with session_factory() as db:  # the request's own session may be closed while streaming
            yield from log.csv_lines(db, user_id, settings, filters)

    return StreamingResponse(
        stream(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="routing-log.csv"'},
    )
