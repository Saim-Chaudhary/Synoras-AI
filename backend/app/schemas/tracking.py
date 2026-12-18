"""The shape of the data going in and out of the project tracking endpoints (decisions A74)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, StringConstraints
from typing_extensions import Annotated

ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
SuggestionKind = Literal["task_done", "task_new", "decision", "tech", "solution", "note"]
FactKind = Literal["decision", "tech", "solution", "note"]
SuggestionStatus = Literal["pending", "accepted", "rejected"]


class TrackingOut(BaseModel):
    enabled: bool
    provider_set: bool
    pending_count: int
    runs_today: int
    runs_limit: int
    paused: Literal["daily_limit", "provider_limit", "last_run_failed"] | None
    paused_message: str | None


class TrackingUpdate(BaseModel):
    enabled: bool


class SuggestionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    suggestion_id: int
    chat_id: int | None
    kind: SuggestionKind
    payload: str
    task_id: int | None
    evidence: str
    evidence_message_id: int | None
    status: SuggestionStatus
    created_at: datetime
    decided_at: datetime | None


class SuggestionPage(BaseModel):
    items: list[SuggestionOut]
    total: int


class AcceptBody(BaseModel):
    text: ShortText | None = None  # an edited version; not used for task_done (it uses the task's own title)


class AcceptAllOut(BaseModel):
    accepted: int
    failed: int


class CheckOut(BaseModel):
    status: Literal["queued"]


class FactOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    fact_id: int
    kind: FactKind
    text: str
    source_chat_id: int | None
    edited: bool
    created_at: datetime


class FactPage(BaseModel):
    items: list[FactOut]
    total: int


class FactUpdate(BaseModel):
    text: ShortText


class StateOut(BaseModel):
    built: list[str]
    left: list[str]
    decisions: list[str]
    tech: list[str]
    method: Literal["plain", "model"]
    generated_at: datetime | None
    refreshing: bool  # a job that writes the nicer version is on its way
