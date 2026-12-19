"""The multi-agent graph (LangGraph), as far as the checked findings.

    plan -> classify -> research -> review --(gaps, loops left)--> research
                ^                      |
                +---- next subtask ----+--> END

The final answer is NOT a node: it is streamed word by word in stream.py, with the same
StreamedReply that normal chat uses.

The loop limit (BR-5: at most 2 for one task) is checked in _review, in code.
"""

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import TypedDict

from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph

from app.agents import prompts
from app.agents.engine import MAX_STEP_RETRIES, Run, StopTask, finished_status, run_step, safe_short, tier_for
from app.agents.evidence import Found, chat_context, gather
from app.models.agent import AgentRun
from app.rag.embeddings import EmbeddingError
from app.routing.classifier import rate
from app.routing.router import TIER_ORDER
from app.routing.types import Complexity, ModelCallError, Tier

MAX_FINDINGS = 12


@dataclass
class SubtaskWork:
    number: int
    title: str
    question: str
    complexity: Complexity = Complexity.HIGH
    findings: list[dict] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)  # what the reviewer still misses
    checked: bool = False  # the reviewer has seen these findings
    researched_on: Tier | None = None  # the tier that wrote the latest findings


class State(TypedDict, total=False):
    index: int  # the subtask being worked on
    again: bool  # the reviewer sent it back


class Pipeline:
    def __init__(self, run: Run):
        self.run = run
        self.found = Found()
        self.subtasks: list[SubtaskWork] = []
        self.loops = 0  # reviewer -> researcher, for the whole task
        self.stopped: StopTask | None = None

    # ---------- nodes ----------

    def _plan(self, state: State) -> State:
        run = self.run
        request = run.turn.user_text
        complexity = rate(request).level
        run.check()
        step = run.open_step("planner", "Split the request into subtasks", complexity, tier_for("planner", complexity, run.settings))
        maximum = run.settings.agent_max_subtasks
        messages = [
            {"role": "system", "content": prompts.PLANNER_PROMPT.format(maximum=maximum)},
            {"role": "user", "content": prompts.data_block("chat", chat_context(run)) + "\n\nRequest:\n" + request},
        ]
        plan = run_step(run, step, messages, lambda text: prompts.parse_plan(text, maximum), unreadable_retries=1)
        fallback = plan is None
        if fallback:
            plan = [{"title": safe_short(request, 80), "question": request}]
            step.notes.append("The plan could not be read, so the request is handled as one subtask.")
        self.subtasks = [SubtaskWork(number, p["title"], p["question"]) for number, p in enumerate(plan, start=1)]
        stored = [{"number": s.number, "title": safe_short(s.title, 80), "question": safe_short(s.question, 200)} for s in self.subtasks]
        with run.session_factory() as db:
            db.get(AgentRun, run.run_id).plan = stored
            db.commit()
        run.close_step(step, "failed" if fallback else finished_status(step))
        run.emit("plan", {"subtasks": stored, "fallback": fallback})
        return {"index": -1}

    def _classify(self, state: State) -> State:
        index = state["index"] + 1
        subtask = self.subtasks[index]
        subtask.complexity = rate(subtask.question).level  # unsure means High (BR-7)
        return {"index": index, "again": False}

    def _research(self, state: State) -> State:
        run = self.run
        subtask = self.subtasks[state["index"]]
        run.check()
        step = run.open_step("researcher", subtask.title, subtask.complexity, self._research_tier(subtask), subtask.number)
        evidence = self._evidence(step, " ".join([subtask.question, *subtask.gaps]))
        ask = f"Question: {subtask.question}"
        if subtask.gaps:
            ask += "\nThe reviewer said these were missing:\n" + prompts.data_block("review", "\n".join(subtask.gaps))
        messages = [
            {"role": "system", "content": prompts.RESEARCHER_PROMPT},
            {"role": "user", "content": evidence.text + "\n\n" + ask},
        ]
        answer = run_step(run, step, messages, lambda text: prompts.parse_findings(text, evidence.tags), escalate=True)
        # Another round ADDS to what was found: a weaker second answer must not throw the first away.
        known = {f["text"] for f in subtask.findings}
        subtask.findings = [*subtask.findings, *(f for f in answer["findings"] if f["text"] not in known)][:MAX_FINDINGS]
        subtask.missing, subtask.checked, subtask.researched_on = answer["missing"], False, step.tier
        if answer["dropped"]:
            step.notes.append(f"{answer['dropped']} finding(s) without a source were dropped.")
        step.notes.append(f"{len(answer['findings'])} finding(s).")
        run.close_step(step, finished_status(step))
        return {}

    def _research_tier(self, subtask: SubtaskWork) -> Tier:
        """The subtask's tier. When the reviewer sent a Low or Medium result back, one tier
        stronger (FR-21: a result that fails the quality check is run again on a stronger model)."""
        settings = self.run.settings
        tier = tier_for("researcher", subtask.complexity, settings)
        if not subtask.gaps or settings.agent_local_only or subtask.complexity is Complexity.HIGH:
            return tier
        used = TIER_ORDER.index(subtask.researched_on or tier)
        return TIER_ORDER[min(used + 1, len(TIER_ORDER) - 1)]

    def _evidence(self, step, query: str):
        """Retrieval with the same retries as a model step (the embedding model can be busy or off)."""
        run = self.run
        while True:
            try:
                return gather(run, self.found, query)
            except EmbeddingError as error:
                if step.retries >= MAX_STEP_RETRIES:
                    run.close_step(step, "failed", str(error))
                    reason = f'The step "{step.label()}" could not search your documents: {error}'
                    raise StopTask("failed", reason, step.label()) from None
                run.retry(step, ModelCallError("unavailable", str(error)))

    def _review(self, state: State) -> State:
        run, settings = self.run, self.run.settings
        subtask = self.subtasks[state["index"]]
        run.check()
        step = run.open_step("reviewer", subtask.title, subtask.complexity,
                             tier_for("reviewer", subtask.complexity, settings), subtask.number)
        evidence = self._evidence(step, subtask.question)
        material = prompts.data_block("findings", findings_text(subtask))
        messages = [
            {"role": "system", "content": prompts.REVIEWER_PROMPT},
            {"role": "user", "content": f"{evidence.text}\n\n{material}\n\nQuestion: {subtask.question}"},
        ]
        verdict = run_step(run, step, messages, prompts.parse_review)
        subtask.checked = True
        again = False
        if verdict["pass"]:
            subtask.gaps = []
            step.notes.append("Passed.")
        else:
            subtask.gaps = verdict["gaps"] or ["The findings do not answer the question."]
            # Another round needs 2 calls, each later subtask 2, and the answer 1.
            later = len(self.subtasks) - state["index"] - 1
            affordable = settings.agent_max_model_calls_per_task - run.calls >= 2 + 2 * later + 1
            if self.loops < settings.agent_max_review_loops and affordable:
                self.loops += 1
                again = True
                step.notes.append(f"Sent back to research (round {self.loops}).")
            else:
                why = "no rounds left" if self.loops >= settings.agent_max_review_loops else "not enough model calls left"
                step.notes.append(f"Accepted with gaps ({why}): " + safe_short("; ".join(subtask.gaps), 200))
        run.close_step(step, finished_status(step))
        return {"again": again}

    # ---------- the graph ----------

    def _guarded(self, node):
        """A node that cannot go on records why, and the graph ends. (The events of the failed
        step were already sent, so none get lost in an exception.)"""

        def inner(state: State) -> State:
            writer = get_stream_writer()
            self.run.emit = lambda name, data: writer((name, data))
            try:
                return node(state)
            except StopTask as stop:
                self.stopped = stop
                return {}

        return inner

    def _after(self, then):
        return lambda state: END if self.stopped else then(state)

    def events(self) -> Iterator[tuple[str, dict]]:
        graph = StateGraph(State)
        for name in ("plan", "classify", "research", "review"):
            graph.add_node(f"{name}_step", self._guarded(getattr(self, f"_{name}")))
        graph.add_edge(START, "plan_step")
        graph.add_conditional_edges("plan_step", self._after(lambda s: "classify_step"), ["classify_step", END])
        graph.add_conditional_edges("classify_step", self._after(lambda s: "research_step"), ["research_step", END])
        graph.add_conditional_edges("research_step", self._after(lambda s: "review_step"), ["review_step", END])

        def after_review(state: State) -> str:
            if state["again"]:
                return "research_step"
            return "classify_step" if state["index"] + 1 < len(self.subtasks) else END

        graph.add_conditional_edges("review_step", self._after(after_review), ["research_step", "classify_step", END])
        yield from graph.compile().stream({}, stream_mode="custom", config={"recursion_limit": 100})


def findings_text(subtask: SubtaskWork) -> str:
    lines = [f"- {f['text']} " + "".join(f"[{tag}]" for tag in f["sources"]) for f in subtask.findings]
    if subtask.missing:
        lines.append("Not found: " + "; ".join(subtask.missing))
    return "\n".join(lines) or "(nothing was found)"
