"""The routing and cost log (SRS FR-23): one read-only view over three tables.

    subtasks      a normal reply, its chat title, its web search query, a report summary
    agent_steps   one step of a Task-mode run (its web search steps are NOT taken from here)
    web_searches  every Tavily search, of normal chat and of Task mode, with its credits

Every branch joins `chats` and filters on chats.user_id, so a user only ever sees their own rows
(BR-23). Nothing is written here.

Saving (BR-24, an ESTIMATE): for every model call, "what would the same tokens have cost on the
strongest configured model?" minus what the call is estimated to have cost. A local call costs 0.
When a row has no token counts they are guessed from the text length (about 4 characters each) and
the row is marked "estimated". Web searches are not part of the comparison.
"""

import csv
import io
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import Float, Integer, String, and_, case, cast, func, literal, null, or_, select, true, union_all
from sqlalchemy.orm import Session, aliased

from app.core.config import Settings
from app.models.agent import AgentRun, AgentStep
from app.models.chat import Chat, Message, Subtask
from app.models.web import WebSearch
from app.routing.pricing import PRICES, Price

SOURCES = ("reply", "task_step", "web_search")
HISTORY_CHARS = 8000  # the most history that is ever sent with a message
CHARS_PER_TOKEN = 4
CSV_MAX_ROWS = 20000


@dataclass(frozen=True)
class Filters:
    chat_id: int | None = None
    project_id: int | None = None
    date_from: date | None = None
    date_to: date | None = None  # the whole day is included
    tz_offset: int = 0  # minutes, as JavaScript's getTimezoneOffset(): UTC minus local time
    complexity: str | None = None
    model: str | None = None
    source: str | None = None


def strongest(settings: Settings) -> tuple[str, Price] | None:
    """The strongest model that is set up and has a known price: OpenRouter, else Groq."""
    for key, name in (
        (settings.openrouter_api_key, settings.openrouter_model),
        (settings.groq_api_key, settings.groq_model),
    ):
        if key.get_secret_value() and name in PRICES:
            return name, PRICES[name]
    return None


def _tokens(characters):
    return cast(func.greatest(func.round(characters / float(CHARS_PER_TOKEN)), 1), Integer)


def _rows(user_id: int | None, settings: Settings):
    """The union of the three tables, one column list for all of them. `user_id` None means every
    user: only the System page uses that, and only for totals (no rows leave it)."""
    mine = Chat.user_id == user_id if user_id is not None else true()
    earlier = aliased(Message)
    history = (
        select(func.coalesce(func.sum(func.length(earlier.text)), 0))
        .where(earlier.chat_id == Message.chat_id, earlier.message_id < Message.message_id)
        .correlate(Message)
        .scalar_subquery()
    )
    is_reply = Subtask.kind == "reply"
    replies = (
        select(
            literal("reply").label("source"),
            Subtask.subtask_id.label("row_id"),
            Subtask.created_at.label("time"),
            Chat.chat_id.label("chat_id"),
            Chat.title.label("chat_title"),
            Chat.project_id.label("project_id"),
            Message.message_id.label("message_id"),
            Subtask.kind.label("kind"),
            func.left(Subtask.description, 200).label("description"),
            Subtask.complexity.label("complexity"),
            Subtask.tier.label("tier"),
            Subtask.model_used.label("model"),
            Subtask.response_time.label("seconds"),
            Subtask.cost.label("stored_cost"),
            func.coalesce(
                Subtask.tokens_in,
                _tokens(case((is_reply, func.least(history, HISTORY_CHARS)), else_=func.length(Subtask.description))),
            ).label("tokens_in"),
            func.coalesce(
                Subtask.tokens_out, _tokens(case((is_reply, func.length(Message.text)), else_=40))
            ).label("tokens_out"),
            or_(Subtask.tokens_estimated, Subtask.tokens_in.is_(None), Subtask.tokens_out.is_(None)).label("estimated"),
            func.coalesce(Subtask.note.like("%Planned %answered by%"), False).label("fallback"),
            cast(null(), String).label("status"),
            Subtask.note.label("note"),
            cast(null(), Integer).label("credits"),
        )
        .join(Message, Message.message_id == Subtask.message_id)
        .join(Chat, Chat.chat_id == Message.chat_id)
        .where(mine)
    )
    asked = AgentStep.model.is_not(None)  # a step that no model answered used no tokens
    steps = (
        select(
            literal("task_step"),
            AgentStep.step_id,
            AgentStep.started_at,
            Chat.chat_id,
            Chat.title,
            Chat.project_id,
            AgentRun.message_id,
            AgentStep.agent,
            AgentStep.subtask,
            AgentStep.complexity,
            AgentStep.tier,
            AgentStep.model,
            AgentStep.seconds,
            AgentStep.cost,
            case((asked, func.coalesce(AgentStep.tokens_in, _tokens(func.length(AgentStep.subtask))))),
            case((asked, func.coalesce(AgentStep.tokens_out, 200))),
            and_(asked, or_(AgentStep.tokens_in.is_(None), AgentStep.tokens_out.is_(None))),
            func.coalesce(AgentStep.note.like("%answered by%"), False),
            AgentStep.status,
            func.coalesce(AgentStep.error, AgentStep.note),
            cast(null(), Integer),
        )
        .join(AgentRun, AgentRun.run_id == AgentStep.run_id)
        .join(Chat, Chat.chat_id == AgentRun.chat_id)
        .where(mine, AgentStep.agent != "web_search")
    )
    searches = (
        select(
            literal("web_search"),
            WebSearch.search_id,
            WebSearch.created_at,
            Chat.chat_id,
            Chat.title,
            Chat.project_id,
            WebSearch.message_id,
            literal("web_search"),
            literal("Web search"),
            cast(null(), String),
            cast(null(), String),
            literal("Tavily"),
            WebSearch.seconds,
            cast(WebSearch.credits * settings.web_search_price_per_credit, Float),
            cast(null(), Integer),
            cast(null(), Integer),
            literal(False),
            literal(False),
            WebSearch.status,
            cast(null(), String),
            WebSearch.credits,
        )
        .join(Chat, Chat.chat_id == WebSearch.chat_id)
        .where(mine)
    )
    return union_all(replies, steps, searches).subquery("log")


def _view(user_id: int | None, settings: Settings, filters: Filters):
    """The filtered rows with the two numbers worked out: `cost` and `baseline_cost`."""
    log = _rows(user_id, settings)
    called = and_(log.c.source != "web_search", log.c.model.is_not(None))
    known_price = case(
        *[
            (log.c.model == name, (log.c.tokens_in * p.input_per_million + log.c.tokens_out * p.output_per_million) / 1e6)
            for name, p in PRICES.items()
        ],
    )
    cost = func.coalesce(log.c.stored_cost, case((log.c.tier == "local", 0.0), else_=known_price))
    best = strongest(settings)
    if best is None:
        baseline = cast(null(), Float)
    else:
        price = best[1]
        baseline = case(
            (called, (log.c.tokens_in * price.input_per_million + log.c.tokens_out * price.output_per_million) / 1e6)
        )
    query = select(
        *[c for c in log.c if c.name != "stored_cost"],
        cast(cost, Float).label("cost"),
        cast(baseline, Float).label("baseline_cost"),
    )
    offset = timedelta(minutes=filters.tz_offset)
    if filters.chat_id is not None:
        query = query.where(log.c.chat_id == filters.chat_id)
    if filters.project_id is not None:
        query = query.where(log.c.project_id == filters.project_id)
    if filters.date_from is not None:
        start = datetime.combine(filters.date_from, time.min, timezone.utc) + offset
        query = query.where(log.c.time >= start)
    if filters.date_to is not None:
        end = datetime.combine(filters.date_to, time.min, timezone.utc) + timedelta(days=1) + offset
        query = query.where(log.c.time < end)
    if filters.complexity:
        query = query.where(log.c.complexity == filters.complexity)
    if filters.model:
        query = query.where(log.c.model == filters.model)
    if filters.source:
        query = query.where(log.c.source == filters.source)
    return query.subquery("view")


def _order(view, sort: str, order: str):
    column = {"time": view.c.time, "cost": view.c.cost, "duration": view.c.seconds}[sort]
    first = column.asc() if order == "asc" else column.desc()
    return (first.nulls_last(), view.c.time.desc(), view.c.source, view.c.row_id.desc())


def rows(db: Session, user_id: int, settings: Settings, filters: Filters, *, sort: str = "time",
         order: str = "desc", limit: int = 25, offset: int = 0) -> tuple[int, list[dict]]:
    view = _view(user_id, settings, filters)
    total = db.scalar(select(func.count()).select_from(view))
    found = db.execute(select(view).order_by(*_order(view, sort, order)).limit(limit).offset(offset))
    return total, [dict(row._mapping) for row in found]


def models(db: Session, user_id: int, settings: Settings) -> list[str]:
    view = _view(user_id, settings, Filters())
    return list(db.scalars(select(view.c.model).where(view.c.model.is_not(None)).distinct().order_by(view.c.model)))


def summary(db: Session, user_id: int | None, settings: Settings, filters: Filters) -> dict:
    view = _view(user_id, settings, filters)
    comparable = and_(view.c.baseline_cost.is_not(None), view.c.cost.is_not(None))
    web = view.c.source == "web_search"
    one = db.execute(
        select(
            func.count(),
            func.count().filter(web),
            func.coalesce(func.sum(view.c.credits), 0),
            func.coalesce(func.sum(view.c.cost), 0.0),
            func.avg(view.c.seconds),
            func.coalesce(func.sum(view.c.baseline_cost).filter(comparable), 0.0),
            func.coalesce(func.sum(view.c.cost).filter(comparable), 0.0),
            func.count().filter(view.c.estimated),
        )
    ).one()
    calls, searches, credits, total, average, baseline, compared, estimated = one

    def buckets(key, *order_by) -> list[dict]:
        found = db.execute(
            select(key.label("key"), func.count().label("calls"), func.coalesce(func.sum(view.c.cost), 0.0).label("cost"))
            .where(key.is_not(None))
            .group_by(key)
            .order_by(*(order_by or (func.count().desc(), key)))
        )
        return [{"key": str(row.key), "calls": row.calls, "cost": round(row.cost, 6)} for row in found]

    # the day as the user's clock shows it
    local_day = func.date(func.timezone("UTC", view.c.time) - timedelta(minutes=filters.tz_offset))
    best = strongest(settings)
    saving = baseline - compared
    return {
        "calls": calls,
        "model_calls": calls - searches,
        "web_searches": searches,
        "web_credits": credits,
        "total_cost": round(total, 6),
        "average_seconds": None if average is None else round(float(average), 3),
        "baseline_cost": round(baseline, 6),
        "compared_cost": round(compared, 6),
        "saving": round(saving, 6),
        "saving_percent": round(saving * 100 / baseline, 1) if baseline else None,
        "estimated_rows": estimated,
        "strongest_model": best[0] if best else None,
        "by_complexity": buckets(view.c.complexity),
        "by_model": buckets(view.c.model, func.sum(view.c.cost).desc().nulls_last(), view.c.model),
        "per_day": buckets(local_day, local_day),
    }


# ---------- CSV ----------

CSV_COLUMNS = (
    "time", "source", "kind", "chat_title", "description", "complexity", "tier", "model", "seconds",
    "cost", "baseline_cost", "tokens_in", "tokens_out", "estimated", "fallback", "status", "credits", "note",
)


def safe_cell(value) -> str:
    """Text that a spreadsheet would run as a formula starts with a quote mark instead."""
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.isoformat()
    text = str(value)
    if isinstance(value, str) and text.lstrip()[:1] in ("=", "+", "-", "@") or text[:1] in ("\t", "\r"):
        return "'" + text
    return text


def csv_lines(db: Session, user_id: int, settings: Settings, filters: Filters) -> Iterator[str]:
    """One line at a time, so a long log is never held in memory as one big string."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)

    def line(cells) -> str:
        writer.writerow(cells)
        text = buffer.getvalue()
        buffer.seek(0)
        buffer.truncate()
        return text

    yield line(CSV_COLUMNS)
    view = _view(user_id, settings, filters)
    query = select(view).order_by(*_order(view, "time", "desc")).limit(CSV_MAX_ROWS)
    for row in db.execute(query.execution_options(yield_per=500)):
        yield line([safe_cell(row._mapping[name]) for name in CSV_COLUMNS])
