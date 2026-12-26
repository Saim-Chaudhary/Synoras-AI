"""The shape of the routing and cost log sent to the browser (SRS FR-23)."""

from datetime import datetime

from pydantic import BaseModel


class LogRow(BaseModel):
    source: str  # reply, task_step or web_search
    row_id: int
    time: datetime
    chat_id: int
    chat_title: str
    project_id: int | None
    message_id: int | None
    kind: str  # reply, title, search_query, report, an agent name, or web_search
    description: str
    complexity: str | None  # a web search has none
    tier: str | None
    model: str | None
    seconds: float
    cost: float | None  # estimated, US dollars
    baseline_cost: float | None  # the same tokens on the strongest model
    tokens_in: int | None
    tokens_out: int | None
    estimated: bool  # token counts were guessed from the text length
    fallback: bool  # another tier answered than the planned one
    status: str | None
    note: str | None
    credits: int | None  # web searches only


class LogPage(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[LogRow]


class Bucket(BaseModel):
    key: str
    calls: int
    cost: float


class Summary(BaseModel):
    calls: int
    model_calls: int
    web_searches: int
    web_credits: int
    total_cost: float
    average_seconds: float | None
    baseline_cost: float  # of the calls that can be compared
    compared_cost: float  # what those same calls cost
    saving: float
    saving_percent: float | None
    estimated_rows: int
    strongest_model: str | None  # None: no configured model has a known price
    by_complexity: list[Bucket]
    by_model: list[Bucket]
    per_day: list[Bucket]
