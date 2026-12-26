"""What the user can do with suggestions, facts and the switch (decisions A74). Every function gets a
project that the caller already proved is the user's own (api/deps: own_project)."""

import logging

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import clock
from app.core.config import Settings
from app.models.chat import Chat
from app.models.project import Project
from app.models.tracking import (
    ACCEPTED,
    PENDING,
    REJECTED,
    ProjectFact,
    ProjectSuggestion,
    ProjectTrackingRun,
)
from app.services import project_service
from app.services.project_service import ProjectError
from app.tracking import analysis, guard, state

logger = logging.getLogger(__name__)

PAUSE_MESSAGE = "Project tracking is paused. Try again later."
RECENT_FAILURE_MINUTES = 60


class TrackingError(Exception):
    """kind is one of: not_found, conflict, invalid, limit."""

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind, self.message = kind, message


# ---------- overview ----------


def overview(db: Session, project: Project, settings: Settings) -> dict:
    now = clock.now()
    used = analysis.runs_today(db, project.user_id, now)
    limit = settings.project_tracking_max_runs_per_day
    pending = db.scalar(
        select(func.count()).select_from(ProjectSuggestion).where(
            ProjectSuggestion.project_id == project.project_id, ProjectSuggestion.status == PENDING
        )
    ) or 0
    paused = None
    if analysis.tier_for(settings) is not None and project.tracking_enabled:
        if used >= limit:
            paused = "daily_limit"
        else:
            last = db.scalar(
                select(ProjectTrackingRun).where(ProjectTrackingRun.project_id == project.project_id)
                .order_by(ProjectTrackingRun.started_at.desc(), ProjectTrackingRun.run_id.desc()).limit(1)
            )
            if last is not None and last.outcome != analysis.OK and (now - last.started_at).total_seconds() < RECENT_FAILURE_MINUTES * 60:
                paused = "provider_limit" if last.outcome == analysis.RATE_LIMITED else "last_run_failed"
    return {
        "enabled": project.tracking_enabled,
        "provider_set": analysis.tier_for(settings) is not None,
        "pending_count": pending,
        "runs_today": used,
        "runs_limit": limit,
        "paused": paused,
        "paused_message": PAUSE_MESSAGE if paused else None,
    }


def set_enabled(db: Session, project: Project, enabled: bool, settings: Settings) -> Project:
    project.tracking_enabled = enabled
    db.commit()
    if enabled:
        state.request(db, project, settings)
    return project


# ---------- suggestions ----------


def own_suggestion(db: Session, project: Project, suggestion_id: int) -> ProjectSuggestion:
    found = db.scalar(
        select(ProjectSuggestion).where(
            ProjectSuggestion.suggestion_id == suggestion_id, ProjectSuggestion.project_id == project.project_id
        )
    )
    if found is None:
        raise TrackingError("not_found", "Suggestion not found")
    return found


def list_suggestions(db: Session, project: Project, status: str | None, limit: int, offset: int) -> tuple[list[ProjectSuggestion], int]:
    base = select(ProjectSuggestion).where(ProjectSuggestion.project_id == project.project_id)
    if status:
        base = base.where(ProjectSuggestion.status == status)
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    newest_first = base.order_by(ProjectSuggestion.created_at.desc(), ProjectSuggestion.suggestion_id.desc())
    rows = list(db.scalars(newest_first.limit(limit).offset(offset)))
    return rows, total


def _fact_count(db: Session, project: Project) -> int:
    return db.scalar(select(func.count()).select_from(ProjectFact).where(ProjectFact.project_id == project.project_id)) or 0


def accept(db: Session, project: Project, suggestion_id: int, settings: Settings, text: str | None = None) -> ProjectSuggestion:
    """Apply a suggestion. A task change goes through the SAME code as a change by hand."""
    suggestion = own_suggestion(db, project, suggestion_id)
    if suggestion.status != PENDING:
        raise TrackingError("conflict", "This suggestion was already decided.")
    payload, edited = suggestion.payload, False
    if text is not None and suggestion.kind != "task_done":
        cleaned = guard.clean_payload(text)
        if cleaned is None:
            raise TrackingError("invalid", "Use one short sentence, without code, passwords or keys.")
        payload, edited = cleaned, cleaned != suggestion.payload
    if suggestion.kind == "task_done":
        try:
            project_service.update_task(db, project, suggestion.task_id or 0, {"status": "done"})
        except ProjectError:
            raise TrackingError("conflict", "That task no longer exists. Reject this suggestion.") from None
    elif suggestion.kind == "task_new":
        project_service.create_task(db, project, payload[:150], "", None)
    else:
        if _fact_count(db, project) >= settings.project_tracking_max_facts:
            raise TrackingError("limit", f"This project has {settings.project_tracking_max_facts} saved items. Delete some first.")
        db.add(
            ProjectFact(
                project_id=project.project_id, kind=suggestion.kind, text=payload,
                source_chat_id=suggestion.chat_id, edited=edited, created_at=clock.now(),
            )
        )
    suggestion.payload, suggestion.status, suggestion.decided_at = payload, ACCEPTED, clock.now()
    db.commit()
    state.request(db, project, settings)
    return suggestion


def reject(db: Session, project: Project, suggestion_id: int) -> ProjectSuggestion:
    """The row stays (with its hash) so the same idea is never proposed again."""
    suggestion = own_suggestion(db, project, suggestion_id)
    if suggestion.status != PENDING:
        raise TrackingError("conflict", "This suggestion was already decided.")
    suggestion.status, suggestion.decided_at = REJECTED, clock.now()
    db.commit()
    return suggestion


def accept_all(db: Session, project: Project, settings: Settings) -> dict:
    waiting = select(ProjectSuggestion.suggestion_id).where(
        ProjectSuggestion.project_id == project.project_id, ProjectSuggestion.status == PENDING
    )
    ids = list(db.scalars(waiting.order_by(ProjectSuggestion.suggestion_id)))
    done, failed = 0, 0
    for suggestion_id in ids:
        try:
            accept(db, project, suggestion_id, settings)
            done += 1
        except TrackingError:
            db.rollback()
            failed += 1
    return {"accepted": done, "failed": failed}


# ---------- check a chat now ----------


def own_project_chat(db: Session, project: Project, chat_id: int) -> Chat:
    chat = db.scalar(select(Chat).where(Chat.chat_id == chat_id, Chat.project_id == project.project_id, Chat.user_id == project.user_id))
    if chat is None:
        raise TrackingError("not_found", "Chat not found in this project")
    return chat


def enqueue_check(project_id: int, chat_id: int) -> None:
    from app.workers import tasks  # imported here: tasks imports this module

    tasks.tracking_analyse_task.apply_async(args=[project_id, chat_id, True], retry=False)


def check_now(db: Session, project: Project, chat_id: int, settings: Settings) -> str:
    """The "Check this chat for updates" button. Returns "queued"."""
    own_project_chat(db, project, chat_id)
    if not project.tracking_enabled:
        raise TrackingError("conflict", "Project tracking is switched off for this project.")
    if analysis.tier_for(settings) is None:
        raise TrackingError("conflict", "No model is set for project tracking (PROJECT_TRACKING_PROVIDER).")
    if analysis.runs_today(db, project.user_id, clock.now()) >= settings.project_tracking_max_runs_per_day:
        raise TrackingError("limit", PAUSE_MESSAGE + " The daily limit is reached.")
    try:
        enqueue_check(project.project_id, chat_id)
    except Exception:
        logger.warning("Could not queue the check of chat %s", chat_id, exc_info=True)
        raise TrackingError("conflict", "The background worker is not reachable. Check that Redis is running.") from None
    return "queued"


# ---------- facts ----------


def list_facts(db: Session, project: Project, kind: str | None, limit: int, offset: int) -> tuple[list[ProjectFact], int]:
    base = select(ProjectFact).where(ProjectFact.project_id == project.project_id)
    if kind:
        base = base.where(ProjectFact.kind == kind)
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = list(db.scalars(base.order_by(ProjectFact.created_at.desc(), ProjectFact.fact_id.desc()).limit(limit).offset(offset)))
    return rows, total


def own_fact(db: Session, project: Project, fact_id: int) -> ProjectFact:
    found = db.scalar(select(ProjectFact).where(ProjectFact.fact_id == fact_id, ProjectFact.project_id == project.project_id))
    if found is None:
        raise TrackingError("not_found", "Item not found")
    return found


def edit_fact(db: Session, project: Project, fact_id: int, text: str, settings: Settings) -> ProjectFact:
    fact = own_fact(db, project, fact_id)
    cleaned = guard.clean_payload(text)
    if cleaned is None:
        raise TrackingError("invalid", "Use one short sentence, without code, passwords or keys.")
    fact.text, fact.edited, fact.embedding = cleaned, True, None  # embedded again when needed
    db.commit()
    state.request(db, project, settings)
    return fact


def delete_fact(db: Session, project: Project, fact_id: int, settings: Settings) -> None:
    db.delete(own_fact(db, project, fact_id))
    db.commit()
    state.request(db, project, settings)
