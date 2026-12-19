"""Is web search available, how much was used today, and the web_searches log.

Normal chat and Task mode share one daily limit, counted from that table.
"""

import logging
import time
from dataclasses import dataclass, field
from datetime import timezone

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core import clock
from app.core.config import Settings
from app.models.web import WebSearch
from app.services.chat_stream_types import SessionFactory
from app.websearch import tavily

logger = logging.getLogger(__name__)

LIMIT_NOTE = "The web search limit for today was reached, so this answer does not use the web."


def available(settings: Settings) -> bool:
    return settings.web_search_enabled and bool(settings.tavily_api_key.get_secret_value())


def used_today(db: Session, user_id: int) -> int:
    start = clock.now().astimezone(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    return db.scalar(select(func.count()).select_from(WebSearch).where(WebSearch.user_id == user_id, WebSearch.created_at >= start))


def remaining(db: Session, user_id: int, settings: Settings) -> int:
    return max(settings.web_search_max_per_day - used_today(db, user_id), 0)


@dataclass
class Outcome:
    query: str
    status: str  # ok, failed or rate_limited
    results: list[dict] = field(default_factory=list)
    credits: int = 0
    seconds: float = 0.0
    problem: str | None = None

    def note(self) -> str | None:
        """The short sentence added to an answer when the search did not work."""
        if self.status == "ok":
            return None
        return f"Web search was not available ({self.problem}), so this answer does not use it."


def run(query: str, settings: Settings) -> Outcome:
    """One search. Touches no database, so Task mode can run several at the same time."""
    started = time.perf_counter()
    logger.info("Web search: query of %s characters", len(query))  # never the words themselves
    try:
        results, credits = tavily.search(query, settings)
        outcome = Outcome(query, "ok", results, credits)
    except tavily.SearchFailed as error:
        outcome = Outcome(query, error.status, problem=error.message)
    outcome.seconds = round(time.perf_counter() - started, 3)
    return outcome


def record(session_factory: SessionFactory, outcome: Outcome, *, user_id: int, chat_id: int, run_id: int | None = None) -> int:
    with session_factory() as db:
        row = WebSearch(
            user_id=user_id, chat_id=chat_id, run_id=run_id, query_length=len(outcome.query),
            result_count=len(outcome.results), credits=outcome.credits, seconds=outcome.seconds,
            status=outcome.status, created_at=clock.now(),
        )
        db.add(row)
        db.commit()
        return row.search_id


def link_to_reply(db: Session, search_ids: list[int], message_id: int) -> None:
    if search_ids:
        db.execute(update(WebSearch).where(WebSearch.search_id.in_(search_ids)).values(message_id=message_id))
