"""Task mode: read the steps of an answer, stop a running task, and the settings (FR-18, FR-19, FR-22)."""

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.agents import service
from app.api.deps import get_current_user
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.user import User
from app.schemas.agent import AgentSettingsOut, TaskDetail

router = APIRouter(tags=["task mode"])


@router.get("/chats/{chat_id}/messages/{message_id}/steps", response_model=TaskDetail)
def message_steps(chat_id: int, message_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The plan and every agent step behind one answer."""
    detail = service.task_of_message(db, user.user_id, chat_id, message_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="No task steps for this message")
    return detail


@router.post("/agent-runs/{run_id}/cancel", status_code=204)
def cancel_task(run_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Stop button: the task ends before its next step and keeps what is finished."""
    if not service.request_cancel(db, user.user_id, run_id):
        raise HTTPException(status_code=404, detail="Task not found")
    return Response(status_code=204)


@router.get("/settings/agents", response_model=AgentSettingsOut)
def agent_settings(user: User = Depends(get_current_user), db: Session = Depends(get_db),
                   settings: Settings = Depends(get_settings)):
    return AgentSettingsOut(local_only=settings.agent_local_only, max_tasks_per_day=settings.agent_max_tasks_per_day,
                            used_today=service.used_today(db, user.user_id))
