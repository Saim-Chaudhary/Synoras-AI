"""Runs ONE agent step and writes its log row.

A step is: ask a model, check the answer. Around that:
  * fallback   the same rule as chat (router.next_tier). Never in local only mode.
  * time limit one attempt may take AGENT_STEP_TIMEOUT_SECONDS (FR-19).
  * retries    a failed step is tried again up to 2 times (FR-19).
  * quality    an unreadable researcher answer is retried on a stronger tier (FR-21).
  * caps       model calls and time for the whole task, and the Stop button.
Whatever happens, the step is logged once, with "success", "retried", "failed" or "cancelled".
"""

import logging
import queue
import threading
import time
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import select

from app.core import clock
from app.core.config import Settings
from app.memory.safety import secret_in
from app.models.agent import AgentRun, AgentStep
from app.routing.model_client import ModelResult, StreamedReply, call_model
from app.routing.router import TIER_ORDER, next_tier
from app.routing.types import TIER_FOR_COMPLEXITY, Complexity, ModelCallError, Tier
from app.services.chat_service import Turn
from app.services.chat_stream_types import SessionFactory

logger = logging.getLogger(__name__)

MAX_STEP_RETRIES = 2  # FR-19
# A local attempt inside a task gets this long, then the next tier answers (not in local only mode).
LOCAL_ATTEMPT_SECONDS = 8
LOCAL_ONLY_TASK_SECONDS = 420  # a small local model needs far longer than the fast default
# The most each agent may write. A free cloud plan allows only so many tokens a minute.
OUTPUT_TOKENS = {"planner": 700, "researcher": 900, "reviewer": 600, "responder": 1800}
RATE_LIMIT_WAIT_SECONDS = 12  # a rate limit needs longer than an ordinary retry
# If every failure is one of these and no model has answered yet, no model is reachable.
NOT_REACHABLE = {"not_configured", "unavailable", "unreachable", "auth", "model_not_found", "timeout"}


class StopTask(Exception):
    """The task cannot go on. kind: cancelled, failed, no_model, calls or time."""

    def __init__(self, kind: str, reason: str, failed_step: str | None = None):
        super().__init__(reason)
        self.kind = kind
        self.reason = reason
        self.failed_step = failed_step


def safe_short(text: str, limit: int) -> str:
    """What may be written to the log: short, and nothing that looks like a password or key."""
    text = " ".join(text.split())
    return "[hidden: it looks like a secret]" if secret_in(text) else text[:limit]


def one_at_a_time(session_factory: SessionFactory, lock: threading.RLock) -> SessionFactory:
    """Researchers run at the same time, so their database work takes turns."""

    @contextmanager
    def open_session():
        with lock, session_factory() as db:
            yield db

    return open_session


def task_seconds(settings: Settings) -> float:
    if settings.agent_local_only:
        return max(settings.agent_task_timeout_seconds, LOCAL_ONLY_TASK_SECONDS)
    return settings.agent_task_timeout_seconds


def fallback_tier(failed: Tier, kind: str, tried: list[Tier], settings: Settings) -> Tier | None:
    """The same rule as chat, with one difference: a task whose cloud model is only rate limited
    waits and tries again. It never drops to the local model, which would be far too slow."""
    if settings.agent_local_only:
        return None
    following = next_tier(failed, kind, tried)
    if following is Tier.LOCAL and kind == "rate_limited":
        return None
    return following


TIER_NAMES = {Tier.LOCAL: "Local", Tier.SMALL_CLOUD: "Small cloud", Tier.STRONG_CLOUD: "Strong cloud"}


def fallback_note(failed: Tier, used: Tier, error: ModelCallError) -> str:
    """What the Steps panel says when another tier answered."""
    if error.kind == "not_configured":
        return f"{TIER_NAMES[failed]} is not set up, used {TIER_NAMES[used]}."
    return f"{TIER_NAMES[failed]} unavailable ({safe_short(error.message, 120)}), used {TIER_NAMES[used]}."


def tier_for(agent: str, complexity: Complexity, settings: Settings) -> Tier:
    """Researcher and responder use the subtask's tier. Planner and reviewer use the Medium
    tier (the least they may use). Local only mode puts everything on Ollama."""
    if settings.agent_local_only:
        return Tier.LOCAL
    if agent in ("planner", "reviewer"):
        return Tier.SMALL_CLOUD
    return TIER_FOR_COMPLEXITY[complexity]


@dataclass
class Step:
    """One step while it runs."""

    position: int
    agent: str
    subtask_no: int | None
    subtask: str
    complexity: Complexity
    tier: Tier | None  # None: a web search, which is not a model
    started_at: datetime
    started: float
    model: str | None = None
    tokens_in: int | None = None
    tokens_out: int | None = None
    cost: float | None = None
    retries: int = 0
    notes: list[str] = field(default_factory=list)
    closed: bool = False

    def add(self, result: ModelResult) -> None:
        """Count one answered call (a step can have several: retries cost too)."""
        self.tier, self.model = result.tier, result.model
        counts = (("tokens_in", result.tokens_in), ("tokens_out", result.tokens_out), ("cost", result.estimated_cost_usd))
        for name, value in counts:
            if value is not None:
                setattr(self, name, (getattr(self, name) or 0) + value)

    def label(self) -> str:
        names = {"planner": "Planning", "web_search": "Web search", "researcher": "Research", "reviewer": "Review",
                 "responder": "Answer"}
        return names[self.agent] + (f": {self.subtask}" if self.subtask_no else "")


class Run:
    """The state of one task. `emit` sends an event to the browser."""

    def __init__(self, run_id: int, turn: Turn, settings: Settings, session_factory: SessionFactory,
                 sleep: Callable[[float], None] = time.sleep):
        self.run_id = run_id
        self.turn = turn
        self.settings = settings
        self.lock = threading.RLock()  # for the counters and the database, see one_at_a_time
        self.session_factory = one_at_a_time(session_factory, self.lock)
        self.sleep = sleep
        self.emit: Callable[[str, dict], None] = lambda name, data: None
        self.started = time.monotonic()
        self.calls = 0
        self.position = 0
        self.answered = 0  # model calls that returned an answer
        self.cost = 0.0
        self.open_steps: list[Step] = []

    # ---------- limits ----------

    def seconds_left(self) -> float:
        return task_seconds(self.settings) - (time.monotonic() - self.started)

    def cancelled(self) -> bool:
        with self.session_factory() as db:
            return bool(db.scalar(select(AgentRun.cancel_requested).where(AgentRun.run_id == self.run_id)))

    def check(self) -> None:
        """Called between steps: Stop is cooperative, a running model call is not cut off."""
        if self.cancelled():
            raise StopTask("cancelled", "You stopped the task.")
        if self.seconds_left() <= 0:
            limit = f"{task_seconds(self.settings):g}"
            raise StopTask("time", f"The time limit of {limit} seconds for one task was reached.")

    def use_call(self) -> None:
        maximum = self.settings.agent_max_model_calls_per_task
        with self.lock:
            if self.calls >= maximum:
                raise StopTask("calls", f"The limit of {maximum} model calls for one task was reached.")
            self.calls += 1

    def give_back_call(self, error: ModelCallError) -> None:
        """A tier that is not set up in .env fails before any model is asked: that is not a call."""
        if error.kind == "not_configured":
            with self.lock:
                self.calls -= 1

    def give_back_local_call(self) -> None:
        """A local attempt that was given up, with another model taking over, costs nothing. Without
        this a slow computer used up the limit and no call was left to write the answer."""
        with self.lock:
            self.calls -= 1

    # ---------- steps and their log ----------

    def open_step(self, agent: str, subtask: str, complexity: Complexity, tier: Tier | None,
                  subtask_no: int | None = None) -> Step:
        with self.lock:
            self.position += 1
            step = Step(self.position, agent, subtask_no, safe_short(subtask, 200), complexity, tier, clock.now(), time.monotonic())
            self.open_steps.append(step)
        self.emit("step_start", {"position": step.position, "agent": agent, "subtask_no": subtask_no,
                                 "subtask": step.subtask, "complexity": complexity.value, "tier": tier and tier.value})
        return step

    def close_step(self, step: Step, status: str, error: str | None = None, seconds: float | None = None) -> None:
        with self.lock:
            if step.closed:
                return
            step.closed = True
            self.open_steps.remove(step)
            self.cost = round(self.cost + (step.cost or 0.0), 6)
        seconds = round(time.monotonic() - step.started, 3) if seconds is None else seconds
        note = " ".join(step.notes)[:500] or None
        error = safe_short(error, 300) if error else None
        tier = step.tier.value if step.tier else None
        with self.session_factory() as db:
            db.add(AgentStep(
                run_id=self.run_id, position=step.position, agent=step.agent, subtask_no=step.subtask_no,
                subtask=step.subtask, complexity=step.complexity.value, tier=tier, model=step.model,
                started_at=step.started_at, seconds=seconds, tokens_in=step.tokens_in, tokens_out=step.tokens_out,
                cost=step.cost, retries=step.retries, status=status, note=note, error=error,
            ))
            db.commit()
        self.emit("step_done", {"position": step.position, "agent": step.agent, "status": status,
                                "tier": tier, "model": step.model, "seconds": seconds,
                                "cost": step.cost, "retries": step.retries, "note": note, "error": error})

    # ---------- retries ----------

    def retry(self, step: Step, error: ModelCallError) -> None:
        step.retries += 1
        logger.warning("Task %s: retry %s of step %s (%s), %s", self.run_id, step.retries, step.position, step.agent, error.kind)
        self.emit("retry", {"position": step.position, "attempt": step.retries, "reason": safe_short(error.message, 200)})
        delay = self.settings.agent_retry_delay_seconds
        if error.kind == "rate_limited" and delay:
            delay = max(delay, min(RATE_LIMIT_WAIT_SECONDS, self.seconds_left() - 10))
        self.sleep(delay)
        self.check()

    def failure(self, step: Step, errors: list[ModelCallError]) -> StopTask:
        """What to raise when a step used up its retries."""
        last = safe_short(errors[-1].message, 200)
        if self.answered == 0 and all(e.kind in NOT_REACHABLE for e in errors):
            return StopTask("no_model", f"No model could be reached, so the task was stopped. {last}", step.label())
        return StopTask("failed", f'The step "{step.label()}" failed after {step.retries} retries: {last}', step.label())


def _with_time_limit(job: Callable[[], ModelResult], seconds: float, tier: Tier) -> ModelResult:
    """Run a blocking model call, but stop waiting after `seconds`. Python cannot kill a thread:
    the abandoned call ends by itself later and its answer is ignored."""
    box: queue.Queue = queue.Queue(maxsize=1)

    def work() -> None:
        try:
            box.put((True, job()))
        except BaseException as error:  # handed to the waiting thread
            box.put((False, error))

    threading.Thread(target=work, name="agent-step", daemon=True).start()
    try:
        ok, value = box.get(timeout=max(seconds, 0.001))
    except queue.Empty:
        kind = "unavailable" if tier is Tier.LOCAL else "timeout"
        raise ModelCallError(kind, f"No answer within {seconds:.0f} seconds.", tier) from None
    if not ok:
        raise value
    return value


def _ask_local(run: Run, messages: list[dict], max_tokens: int, seconds: float) -> ModelResult:
    """A local call that can really be given up. It is read piece by piece: when the time is over
    the connection is closed and Ollama stops. (Left running, it would also delay the embeddings,
    which Ollama makes too.)"""
    deadline = time.monotonic() + seconds
    reply = StreamedReply(Tier.LOCAL, messages, run.settings, max_tokens=max_tokens, sleep=run.sleep)
    stream = iter(reply)
    try:
        for _ in stream:
            if time.monotonic() > deadline:
                raise ModelCallError("unavailable", f"No answer within {seconds:.0f} seconds.", Tier.LOCAL)
    finally:
        stream.close()
    return reply.result


def _ask(run: Run, step: Step, base: Tier, messages: list[dict]) -> ModelResult:
    """One attempt: the tier, and if it is unavailable the next one, exactly as in chat."""
    tier = base
    tried: list[Tier] = []
    tokens = OUTPUT_TOKENS[step.agent]
    while True:
        run.use_call()
        tried.append(tier)
        step.tier = tier
        limit = min(run.settings.agent_step_timeout_seconds, max(run.seconds_left(), 0.001))
        if tier is Tier.LOCAL and not run.settings.agent_local_only:
            limit = min(limit, LOCAL_ATTEMPT_SECONDS)
        try:
            if tier is Tier.LOCAL:
                job = lambda s=limit: _ask_local(run, messages, tokens, s)  # noqa: E731
            else:
                job = lambda t=tier: call_model(t, messages, run.settings, sleep=run.sleep, max_tokens=tokens)  # noqa: E731
            return _with_time_limit(job, limit, tier)
        except ModelCallError as error:
            run.give_back_call(error)
            following = fallback_tier(tier, error.kind, tried, run.settings)
            if following is None:
                raise
            if tier is Tier.LOCAL and error.kind != "not_configured":  # that one is already given back
                run.give_back_local_call()
            step.notes.append(fallback_note(tier, following, error))
            tier = following


def run_step(run: Run, step: Step, messages: list[dict], parse: Callable[[str], object], *,
             unreadable_retries: int = MAX_STEP_RETRIES, escalate: bool = False):
    """Ask until `parse` accepts an answer. Returns its value.

    Returns None only if the answers stayed unreadable and `unreadable_retries` is smaller than
    the normal limit (the planner: the caller then uses its own fallback). On success the step
    is left OPEN, so the caller can add a note before closing it.
    """
    base = step.tier
    errors: list[ModelCallError] = []
    unreadable = 0
    try:
        while True:
            try:
                result = _ask(run, step, base, messages)
            except ModelCallError as error:
                errors.append(error)
            else:
                step.add(result)
                with run.lock:
                    run.answered += 1
                value = parse(result.text)
                if value is not None:
                    return value
                unreadable += 1
                errors.append(ModelCallError("unreadable", "The answer was not in the expected format.", result.tier))
                if unreadable > unreadable_retries:
                    return None
                stronger = TIER_ORDER.index(result.tier) + 1
                if escalate and not run.settings.agent_local_only and stronger < len(TIER_ORDER):
                    base = TIER_ORDER[stronger]
                    step.notes.append(f"Unreadable answer from {result.tier.value}, asked {base.value}.")
            if step.retries >= MAX_STEP_RETRIES:
                stop = run.failure(step, errors)
                run.close_step(step, "failed", errors[-1].message)
                raise stop
            run.retry(step, errors[-1])
    except StopTask as stop:  # a limit or the Stop button, in the middle of a step
        run.close_step(step, "cancelled" if stop.kind == "cancelled" else "failed", stop.reason)
        raise


def finished_status(step: Step) -> str:
    return "retried" if step.retries else "success"
