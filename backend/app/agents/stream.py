"""Answering one message in Task mode: the events, the final answer, and saving.

In order, the browser gets:

    start        as in chat, plus task=true, run_id and local_only
    step_start   an agent begins (planner, researcher, reviewer, responder)
    retry        that step failed and is tried again
    step_done    status, model, time, cost
    plan         the subtasks
    memories_used / project_state_used   as in chat
    token        the final answer, piece by piece
    partial      instead of a full answer: why it stopped, the failed step, what was found
    sources      as in chat, when documents were used
    done         the answer is saved, with the totals of the task
    error        no model could be reached: nothing is saved

Like chat (decisions A24), the stream opens its own database sessions and saves what exists
when the browser goes away.
"""

import logging
import time
from collections.abc import Iterator

from fastapi.sse import ServerSentEvent

from app.agents import prompts
from app.agents.engine import MAX_STEP_RETRIES, Run, StopTask, finished_status, safe_short, tier_for
from app.agents.pipeline import Pipeline, findings_text
from app.agents.service import summaries_for_messages
from app.core import clock
from app.core.config import Settings
from app.memory import service as memory_service
from app.models.agent import AgentRun
from app.models.chat import Chat, Message
from app.models.retrieval import MessageRetrieval
from app.routing.classifier import rate
from app.routing.model_client import StreamedReply
from app.routing.router import next_tier
from app.routing.types import TIER_FOR_COMPLEXITY, Complexity, ModelCallError
from app.services.chat_service import Turn, now
from app.services.chat_stream import StreamState, after_reply, clean_answer, retrieval_mode, source_list
from app.services.chat_stream_types import SessionFactory

logger = logging.getLogger(__name__)

CANCEL_CHECK_SECONDS = 1.0  # how often Stop is looked for while the answer is written


def _event(name: str, data: dict) -> ServerSentEvent:
    return ServerSentEvent(data=data, event=name)


class TaskStream:
    def __init__(self, turn: Turn, settings: Settings, session_factory: SessionFactory, state: StreamState):
        self.turn = turn
        self.settings = settings
        self.session_factory = session_factory
        self.state = state
        self.rating = rate(turn.user_text)
        self.run: Run | None = None
        self.pipeline: Pipeline | None = None
        self.pending: list[tuple[str, dict]] = []  # events of the responder step, sent by _flush

    # ---------- the run row ----------

    def _create_run(self) -> Run:
        with self.session_factory() as db:
            row = AgentRun(
                user_id=self.turn.user_id, chat_id=self.turn.chat_id, user_message_id=self.turn.user_message_id,
                title=safe_short(self.turn.user_text, 100), local_only=self.settings.agent_local_only,
                started_at=clock.now(),
            )
            db.add(row)
            db.commit()
            run_id = row.run_id
        return Run(run_id, self.turn, self.settings, self.session_factory)

    def _finish_run(self, db, status: str, reason: str | None, message_id: int | None) -> None:
        row = db.get(AgentRun, self.run.run_id)
        if row is None:  # the chat was deleted while the task ran
            return
        row.status, row.reason, row.message_id = status, reason[:300] if reason else None, message_id
        row.model_calls, row.cost = self.run.calls, self.run.cost
        row.seconds = round(time.monotonic() - self.run.started, 3)
        row.finished_at = clock.now()

    # ---------- saving ----------

    def _used(self) -> dict | None:
        return self.pipeline.found.used() if self.turn.use_knowledge else None

    def _save(self, text: str, status: str, reason: str | None, model: str | None) -> int:
        used = self._used()
        with self.session_factory() as db:
            message = Message(chat_id=self.turn.chat_id, sender="assistant", model_used=model,
                              text=text if used is None else clean_answer(used, text))
            db.add(message)
            db.flush()
            if used is not None:
                db.add(MessageRetrieval(
                    message_id=message.message_id, mode=retrieval_mode(used), sources=source_list(used, text),
                    entity_ids=used["entity_ids"], relation_ids=used["relation_ids"], seed_ids=used["seed_ids"],
                ))
            memory_service.link_to_reply(db, message.message_id, list(self.pipeline.found.memories))
            chat = db.get(Chat, self.turn.chat_id)
            if chat is not None:
                chat.updated_at = now()
            self._finish_run(db, status, reason, message.message_id)
            db.commit()
            return message.message_id

    def _done(self, text: str, status: str, reason: str | None, model: str | None, tier: str) -> Iterator[ServerSentEvent]:
        """Save the answer and tell the browser. Nothing happens if it was already saved."""
        if not self.state.claim():
            return
        message_id = self._save(text, status, reason, model)
        after_reply(self.turn, self.settings, self.session_factory, message_id)
        with self.session_factory() as db:
            task = summaries_for_messages(db, [message_id])[message_id]
        used = self._used()
        if used is not None:
            yield _event("sources", {
                "text": clean_answer(used, text), "mode": retrieval_mode(used), "sources": source_list(used, text),
                "entity_count": len(used["entity_ids"]), "relation_count": len(used["relation_ids"]),
            })
        yield _event("done", {
            "message_id": message_id, "model": model, "tier": tier, "planned_tier": tier,
            "fallback_used": False, "fallback_reason": None, "complexity": self.rating.level.value,
            "seconds": task.seconds, "tokens_in": None, "tokens_out": None,
            "estimated_cost_usd": task.estimated_cost_usd, "actual_cost_usd": None, "usage_estimated": False,
            "task": task.model_dump(),
        })

    # ---------- partial results ----------

    def _partial_text(self, stop: StopTask) -> str:
        """Written by code, without a model, from what was finished."""
        parts = [f"**Partial result.** {stop.reason}"]
        done = [s for s in self.pipeline.subtasks if s.findings]
        if done:
            parts.append("What was found before it stopped:")
            for subtask in done:
                unchecked = "" if subtask.checked else " (not checked)"
                parts.append(f"**{subtask.number}. {subtask.title}**{unchecked}\n{findings_text(subtask)}")
        else:
            parts.append("Nothing was finished before it stopped.")
        left = [f"{s.number}. {s.title}" for s in self.pipeline.subtasks if not s.findings]
        if left:
            parts.append("Not researched: " + "; ".join(left))
        return "\n\n".join(parts)

    def _stopped(self, stop: StopTask) -> Iterator[ServerSentEvent]:
        if stop.kind == "no_model":
            if self.state.claim():
                with self.session_factory() as db:
                    self._finish_run(db, "failed", stop.reason, None)
                    db.commit()
            yield _event("error", {"kind": "no_model", "message": stop.reason, "partial_saved": False})
            return
        status = "cancelled" if stop.kind == "cancelled" else "partial"
        text = self._partial_text(stop)
        yield _event("partial", {"reason": stop.reason, "failed_step": stop.failed_step, "text": text})
        yield from self._done(text, status, stop.reason, None, "local" if self.settings.agent_local_only else "small_cloud")

    # ---------- the final answer ----------

    def _flush(self) -> Iterator[ServerSentEvent]:
        while self.pending:
            yield _event(*self.pending.pop(0))

    def _responder_messages(self) -> list[dict]:
        system, *history = self.turn.prompt
        history = history[:-1]  # the request is given again below, with the findings
        blocks = [
            f"Subtask {s.number}: {s.title}\n" + prompts.data_block("findings", findings_text(s))
            + ("\nStill missing: " + prompts.data_block("review", "; ".join(s.gaps)) if s.gaps else "")
            for s in self.pipeline.subtasks
        ]
        numbers = [f"[{s.number}] {s.file_name}" for s in self.pipeline.found.sources.values()]
        sources = "There are no document sources: cite nothing."
        if numbers:
            sources = "Document sources you may cite:\n" + prompts.data_block("list", "\n".join(numbers))
        request = "\n\n".join(["RESEARCH", *blocks, sources, "Request:\n" + self.turn.user_text])
        return [{"role": "system", "content": system["content"] + "\n\n" + prompts.RESPONDER_RULES}, *history,
                {"role": "user", "content": request}]

    def _answer(self) -> Iterator[ServerSentEvent]:
        run = self.run
        order = [Complexity.LOW, Complexity.MEDIUM, Complexity.HIGH]
        complexity = max((s.complexity for s in self.pipeline.subtasks), key=order.index)
        run.check()
        step = run.open_step("responder", "Write the answer", complexity, tier_for("responder", complexity, self.settings))
        yield from self._flush()
        messages = self._responder_messages()
        base = tier = step.tier
        tried = []
        while True:
            run.use_call()
            tried.append(tier)
            step.tier = tier
            reply = StreamedReply(tier, messages, self.settings, sleep=run.sleep)
            self.state.reply = reply
            looked = time.monotonic()
            try:
                for piece in reply:
                    yield _event("token", {"text": piece})
                    if time.monotonic() - looked > CANCEL_CHECK_SECONDS:
                        looked = time.monotonic()
                        if run.cancelled():
                            run.close_step(step, "cancelled", "You stopped the task.")
                            yield from self._flush()
                            yield from self._done(reply.text.strip() + "\n\n*Stopped by you.*", "cancelled",
                                                  "You stopped the task.", reply.partial_result().model, tier.value)
                            return
            except ModelCallError as error:
                if reply.text.strip():
                    # Text is already on the screen: keep it, and say that it was cut short.
                    reason = f'The step "{step.label()}" failed: {safe_short(error.message, 200)}'
                    run.close_step(step, "failed", error.message)
                    yield from self._flush()
                    yield _event("partial", {"reason": reason, "failed_step": step.label(), "text": None})
                    yield from self._done(reply.text.strip() + f"\n\n*Interrupted: {reason}*", "partial", reason,
                                          reply.partial_result().model, tier.value)
                    return
                self.state.reply = None
                run.give_back_call(error)
                following = None if self.settings.agent_local_only else next_tier(tier, error.kind, tried)
                if following is not None:
                    step.notes.append(f"{tier.value} unavailable ({safe_short(error.message, 120)}), used {following.value}.")
                    tier = following
                    continue
                if step.retries >= MAX_STEP_RETRIES:
                    stop = run.failure(step, [error])
                    run.close_step(step, "failed", error.message)
                    yield from self._flush()
                    raise stop from None
                run.retry(step, error)
                yield from self._flush()
                tier, tried = base, []
                continue
            result = reply.result
            step.add(result)
            run.answered += 1
            run.close_step(step, finished_status(step))
            yield from self._flush()
            yield from self._done(result.text, "done", None, result.model, result.tier.value)
            return

    # ---------- the whole task ----------

    def events(self) -> Iterator[ServerSentEvent]:
        self.run = self._create_run()
        self.pipeline = Pipeline(self.run)
        yield _event("start", {
            "chat_id": self.turn.chat_id, "user_message_id": self.turn.user_message_id,
            "complexity": self.rating.level.value, "uncertain": self.rating.uncertain, "reason": self.rating.reason,
            "planned_tier": TIER_FOR_COMPLEXITY[self.rating.level].value,
            "task": True, "run_id": self.run.run_id, "local_only": self.settings.agent_local_only,
        })
        for name, data in self.pipeline.events():
            yield _event(name, data)
        self.run.emit = lambda name, data: self.pending.append((name, data))
        found = self.pipeline.found
        if found.memories:
            yield _event("memories_used", {"memories": [{"memory_id": i, "text": t} for i, t in found.memories.items()]})
        if found.project:
            yield _event("project_state_used", {"project_id": self.turn.project_id})
        try:
            if self.pipeline.stopped:
                raise self.pipeline.stopped
            yield from self._answer()
        except StopTask as stop:
            if self.run.open is not None:  # stopped in the middle of the answer step
                self.run.close_step(self.run.open, "failed", stop.reason)
            yield from self._flush()
            yield from self._stopped(stop)

    def save_unfinished(self) -> None:
        """The stream ended without a saved answer (the browser went away, or a bug). Keep what
        exists. Safe to call more than once."""
        if self.run is None or self.pipeline is None or not self.state.claim():
            return
        try:
            reply = self.state.reply
            written = reply.text.strip() if reply is not None else ""
            reason = "The task was stopped before it finished."
            if written or any(s.findings for s in self.pipeline.subtasks):
                self._save(written or self._partial_text(StopTask("cancelled", reason)), "cancelled", reason, None)
            else:
                with self.session_factory() as db:
                    self._finish_run(db, "cancelled", reason, None)
                    db.commit()
        except Exception:
            logger.exception("Could not save the unfinished task of chat %s", self.turn.chat_id)


def stream_task(turn: Turn, settings: Settings, session_factory: SessionFactory) -> Iterator[ServerSentEvent]:
    task = TaskStream(turn, settings, session_factory, StreamState())
    try:
        yield from task.events()
    except Exception:
        # A bug must never crash the stream: the user gets a message, and the run is closed.
        logger.exception("Unexpected error in the task of chat %s", turn.chat_id)
        if task.run is not None and task.state.claim():
            with session_factory() as db:
                task._finish_run(db, "failed", "Unexpected server error.", None)
                db.commit()
        message = "Something went wrong on the server. Your message is saved: try again."
        yield _event("error", {"kind": "internal", "message": message, "partial_saved": False})
    finally:
        task.save_unfinished()
