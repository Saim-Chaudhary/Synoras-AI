"""Web search settings, and "Create project from this plan" (decisions A96, A98)."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents import layout
from app.api.deps import get_current_user
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.chat import Chat, Message
from app.models.project import ProjectNote
from app.models.user import User
from app.models.web import MessageExtra
from app.schemas.web import PlanOut, ProjectFromPlan, WebSettingsOut
from app.services import project_context, project_service
from app.websearch import service as web_service

router = APIRouter(tags=["web search and plans"])

NOTE_MAX_CHARS = 10000  # the limit of a note written by hand


@router.get("/settings/web", response_model=WebSettingsOut)
def web_settings(user: User = Depends(get_current_user), db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    return WebSettingsOut(available=web_service.available(settings), used_today=web_service.used_today(db, user.user_id),
                          max_per_day=settings.web_search_max_per_day)


@router.post("/chats/{chat_id}/messages/{message_id}/project", response_model=PlanOut, status_code=201)
def create_project_from_plan(chat_id: int, message_id: int, body: ProjectFromPlan,
                             user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Create the project and tasks the user confirmed. Only for your own plan answer, only once.
    The plan's text is saved as the pinned note "Project plan" (decisions A103), and the chat can
    become a chat of the new project."""
    extra = db.scalar(
        select(MessageExtra)
        .join(Message, Message.message_id == MessageExtra.message_id)
        .join(Chat, Chat.chat_id == Message.chat_id)
        .where(MessageExtra.message_id == message_id, Chat.chat_id == chat_id, Chat.user_id == user.user_id)
        .with_for_update(of=MessageExtra)  # two clicks at once: the second one waits, then is refused
    )
    if extra is None or not extra.plan:
        raise HTTPException(status_code=404, detail="There is no plan on this message")
    if extra.plan.get("project_id") is not None:
        raise HTTPException(status_code=409, detail="A project was already created from this plan")
    try:
        project = project_service.create_project(db, user.user_id, body.name, "Created from a plan in a chat.", commit=False)
    except project_service.ProjectError as error:
        raise HTTPException(status_code=409, detail=error.message) from None
    # Saved in the SAME commit as the project, so the row stays locked until both are stored
    # and a second click finds the plan already used (BUG-03).
    extra.plan = {**extra.plan, "project_id": project.project_id}
    message = db.get(Message, message_id)
    if body.move_chat:  # the query above made sure this chat is the user's own
        db.get(Chat, chat_id).project_id = project.project_id
    db.add(ProjectNote(
        project_id=project.project_id, kind="summary", title=project_context.PLAN_TITLE, pinned=True,
        source_chat_id=chat_id, content=message.text.replace(layout.CLOSING, "").strip()[:NOTE_MAX_CHARS],
    ))
    db.commit()
    for task in body.tasks:
        project_service.create_task(db, project, task.title, task.description, None)
    return PlanOut(**extra.plan)
