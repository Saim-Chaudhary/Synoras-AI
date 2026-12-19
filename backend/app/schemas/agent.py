"""The shape of the task log sent to the browser."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class AgentStepOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    position: int
    agent: str  # planner, researcher, reviewer or responder
    subtask_no: int | None
    subtask: str
    complexity: str
    tier: str | None
    model: str | None
    started_at: datetime
    seconds: float
    tokens_in: int | None
    tokens_out: int | None
    cost: float | None
    retries: int
    status: str  # success, retried, failed or cancelled
    note: str | None
    error: str | None


class TaskOut(BaseModel):
    """The totals of one task: the line under its answer."""

    run_id: int
    status: str  # running, done, partial, failed or cancelled
    reason: str | None
    steps: int
    tiers: list[str]
    web_searches: int = 0
    seconds: float | None
    estimated_cost_usd: float | None
    model_calls: int
    local_only: bool


class PlanItem(BaseModel):
    number: int
    title: str
    question: str


class TaskDetail(TaskOut):
    plan: list[PlanItem]
    step_list: list[AgentStepOut]


class AgentSettingsOut(BaseModel):
    local_only: bool
    max_tasks_per_day: int
    used_today: int
