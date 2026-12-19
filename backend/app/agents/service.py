"""Reading the task log (only your own, BR-1), the Stop button and the daily limit."""

from datetime import timezone
from itertools import groupby

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core import clock
from app.models.agent import AgentRun, AgentStep
from app.models.chat import Chat
from app.schemas.agent import AgentStepOut, TaskDetail, TaskOut


def used_today(db: Session, user_id: int) -> int:
    start = clock.now().astimezone(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    return db.scalar(select(func.count()).select_from(AgentRun).where(AgentRun.user_id == user_id, AgentRun.started_at >= start))


def request_cancel(db: Session, user_id: int, run_id: int) -> bool:
    """False when there is no such task of yours. A finished task is left as it is."""
    run = db.scalar(select(AgentRun).where(AgentRun.run_id == run_id, AgentRun.user_id == user_id))
    if run is None:
        return False
    db.execute(update(AgentRun).where(AgentRun.run_id == run_id, AgentRun.status == "running").values(cancel_requested=True))
    db.commit()
    return True


def totals(rows: list[tuple[str, str | None, str | None]]) -> tuple[int, list[str], int]:
    """From (agent, tier, model) rows in order: the number of STAGES, the model tiers that answered
    and the number of web searches. Steps that ran side by side count as one stage."""
    stages = sum(1 for _ in groupby(agent for agent, _, _ in rows))
    tiers = list(dict.fromkeys(tier for _, tier, model in rows if tier and model is not None))
    return stages, tiers, sum(1 for agent, _, _ in rows if agent == "web_search")


def _step_totals(db: Session, run_ids: list[int]) -> dict[int, tuple[int, list[str], int]]:
    rows: dict[int, list] = {}
    for run_id, agent, tier, model in db.execute(
        select(AgentStep.run_id, AgentStep.agent, AgentStep.tier, AgentStep.model)
        .where(AgentStep.run_id.in_(run_ids))
        .order_by(AgentStep.run_id, AgentStep.position)
    ):
        rows.setdefault(run_id, []).append((agent, tier, model))
    return {run_id: totals(found) for run_id, found in rows.items()}


def summary(run: AgentRun, stages: int, tiers: list[str], web_searches: int) -> TaskOut:
    return TaskOut(run_id=run.run_id, status=run.status, reason=run.reason, steps=stages, tiers=tiers,
                   web_searches=web_searches, seconds=run.seconds, estimated_cost_usd=run.cost,
                   model_calls=run.model_calls, local_only=run.local_only)


def summaries_for_messages(db: Session, message_ids: list[int]) -> dict[int, TaskOut]:
    runs = list(db.scalars(select(AgentRun).where(AgentRun.message_id.in_(message_ids))))
    steps = _step_totals(db, [r.run_id for r in runs])
    return {r.message_id: summary(r, *steps.get(r.run_id, (0, [], 0))) for r in runs}


def task_of_message(db: Session, user_id: int, chat_id: int, message_id: int) -> TaskDetail | None:
    """The plan and the steps of one answer. None when it is not yours or was not a task."""
    run = db.scalar(
        select(AgentRun)
        .join(Chat, Chat.chat_id == AgentRun.chat_id)
        .where(AgentRun.message_id == message_id, AgentRun.chat_id == chat_id,
               AgentRun.user_id == user_id, Chat.user_id == user_id)
        .order_by(AgentRun.run_id.desc())
        .limit(1)
    )
    if run is None:
        return None
    rows = list(db.scalars(select(AgentStep).where(AgentStep.run_id == run.run_id).order_by(AgentStep.position)))
    found = totals([(r.agent, r.tier, r.model) for r in rows])
    return TaskDetail(**summary(run, *found).model_dump(), plan=run.plan,
                      step_list=[AgentStepOut.model_validate(r) for r in rows])
