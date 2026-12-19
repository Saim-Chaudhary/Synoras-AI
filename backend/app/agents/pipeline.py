"""The multi-agent graph (LangGraph), as far as the checked findings.

    plan -> research -> review --(serious gap, loop left)--> research

  plan      one model call: the kind of request and 1 to 3 independent subtasks
  research  web searches, then one researcher per subtask. Cloud models and searches run at the
            same time; the local model one after another
  review    one call that checks all findings together. Skipped for a single subtask answered only
            from general knowledge and the web

The final answer is NOT a node: it is streamed in stream.py. The loop limit (BR-5) is checked here,
in code. Only the worker threads run at the same time; every step row and event is written by the
node itself.
"""

import re
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextvars import copy_context
from dataclasses import dataclass, field
from typing import TypedDict

from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph

from app.agents import layout, prompts
from app.agents.engine import MAX_STEP_RETRIES, Run, StopTask, finished_status, run_step, safe_short, tier_for
from app.agents.evidence import Found, gather, user_messages, with_web
from app.memory.safety import secret_in
from app.models.agent import AgentRun
from app.rag.embeddings import EmbeddingError
from app.routing.classifier import rate
from app.routing.router import TIER_ORDER
from app.routing.types import Complexity, ModelCallError, Tier
from app.websearch import privacy
from app.websearch import service as web_service

MAX_FINDINGS = 12
MIN_SECONDS_FOR_LOOP = 15  # no second round when less than this is left
_NOT_FOUND_IN_MATERIAL = re.compile(r"document|file|source material|material|provided|supplied", re.IGNORECASE)


@dataclass
class SubtaskWork:
    number: int
    title: str
    question: str
    search: str = ""  # the planner's web query, not yet checked for privacy
    complexity: Complexity = Complexity.HIGH
    web: list[dict] = field(default_factory=list)  # search results for this subtask
    findings: list[dict] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)  # what the reviewer still misses
    checked: bool = False  # the reviewer has seen these findings
    researched_on: Tier | None = None  # the tier that wrote the latest findings


class State(TypedDict, total=False):
    todo: list[int]  # which subtasks to research (indexes)


class Pipeline:
    def __init__(self, run: Run):
        self.run = run
        self.found = Found()
        self.kind = "other"
        self.subtasks: list[SubtaskWork] = []
        self.loops = 0  # reviewer -> researcher, for the whole task
        self.stopped: StopTask | None = None

    @property
    def about_mine(self) -> bool:
        return self.kind == "document" or layout.about_my_material(self.run.turn.user_text)

    # ---------- plan ----------

    def _plan(self, state: State) -> State:
        run = self.run
        request = run.turn.user_text
        complexity = rate(request).level
        run.check()
        step = run.open_step("planner", "Split the request into subtasks", complexity, tier_for("planner", complexity, run.settings))
        maximum = run.settings.agent_max_subtasks
        earlier = user_messages(run)
        ask = (prompts.data_block("chat", earlier) + "\n\n" if earlier else "") + "Request:\n" + request
        messages = [{"role": "system", "content": prompts.PLANNER_PROMPT.format(maximum=maximum)}, {"role": "user", "content": ask}]
        # ONE call: an unreadable plan is not asked again (a model that cannot be reached still is).
        plan = run_step(run, step, messages, lambda text: prompts.parse_plan(text, maximum), unreadable_retries=0)
        fallback = plan is None
        if fallback:
            plan = {"type": "other", "subtasks": [{"title": safe_short(request, 80), "question": request, "search": request[:150]}]}
            step.notes.append("The plan could not be read, so the request is handled as one subtask.")
        # Code decides what is a project plan: a planner calls "design a strategy" a plan too, and
        # headings like Architecture and Tech choices make no sense there.
        if layout.is_plan_request(request):
            self.kind = "plan"
        else:
            self.kind = "other" if plan["type"] == "plan" else plan["type"]
        self.subtasks = [SubtaskWork(n, p["title"], p["question"], p["search"]) for n, p in enumerate(plan["subtasks"], start=1)]
        stored = [{"number": s.number, "title": safe_short(s.title, 80), "question": safe_short(s.question, 200)} for s in self.subtasks]
        with run.session_factory() as db:
            db.get(AgentRun, run.run_id).plan = stored
            db.commit()
        run.close_step(step, "failed" if fallback else finished_status(step))
        run.emit("plan", {"subtasks": stored, "fallback": fallback})
        return {"todo": list(range(len(self.subtasks)))}

    # ---------- web ----------

    def _queries(self) -> list[tuple[SubtaskWork, str]]:
        """The searches to make: the planner's queries, checked in code for private text."""
        run = self.run
        if not run.turn.use_web or secret_in(run.turn.user_text):
            return []
        wanted = [(s, s.search) for s in self.subtasks if s.search]
        if not wanted and self.kind in ("plan", "compare", "research"):
            wanted = [(self.subtasks[0], run.turn.user_text)]
        if not wanted:
            return []
        with run.session_factory() as db:
            private = privacy.private_texts(db, run.turn.user_id)
            names = privacy.names_of(db, run.turn.user_id)
            left = web_service.remaining(db, run.turn.user_id, run.settings)
        queries, seen = [], set()
        for subtask, raw in wanted:
            query = privacy.clean_query(raw, private=private, names=names)
            if query and query.lower() not in seen:
                seen.add(query.lower())
                queries.append((subtask, query))
        queries = queries[: run.settings.agent_max_web_searches_per_task]
        if len(queries) > left:
            self.found.web_note = web_service.LIMIT_NOTE
        return queries[:left]

    def _search(self, pool: ThreadPoolExecutor) -> None:
        run = self.run
        jobs = {}
        for subtask, query in self._queries():
            step = run.open_step("web_search", subtask.title, subtask.complexity, None, subtask.number)
            step.model = "Tavily"
            jobs[pool.submit(web_service.run, query, run.settings)] = (step, subtask)
        for job in as_completed(jobs):
            step, subtask = jobs[job]
            outcome = job.result()
            search_id = web_service.record(run.session_factory, outcome, user_id=run.turn.user_id,
                                           chat_id=run.turn.chat_id, run_id=run.run_id)
            self.found.search_ids.append(search_id)
            self.found.queries.append(outcome.query)
            subtask.web = outcome.results
            if outcome.status == "ok":
                step.notes.append(f"{len(outcome.results)} result(s).")
                run.close_step(step, "success", seconds=outcome.seconds)
            else:
                self.found.web_note = outcome.note()
                run.close_step(step, "failed", outcome.problem, seconds=outcome.seconds)

    # ---------- research ----------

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

    def _research(self, state: State) -> State:
        run = self.run
        run.check()
        todo = [self.subtasks[i] for i in state["todo"]]
        for subtask in todo:
            subtask.complexity = rate(subtask.question).level  # unsure means High (BR-7)
        with ThreadPoolExecutor(max_workers=5, thread_name_prefix="agent") as pool:
            if not self.loops:  # a reviewer's remark is never turned into a web search
                self._search(pool)
            prepared = [self._prepare(subtask) for subtask in todo]
            # copy_context: the event writer of LangGraph only works inside the node's context
            together = {pool.submit(copy_context().run, self._ask, *job): job for job in prepared if job[1].tier is not Tier.LOCAL}
            stopped: StopTask | None = None
            for future in as_completed(together):
                try:
                    self._keep(*together[future][:2], future.result())
                except StopTask as stop:
                    stopped = stopped or stop
            for job in prepared:  # the local model: one at a time
                if job[1].tier is Tier.LOCAL and stopped is None:
                    self._keep(*job[:2], self._ask(*job))
        if stopped:
            raise stopped
        return {}

    def _prepare(self, subtask: SubtaskWork):
        """Open the step and collect the material (database work, so one subtask at a time)."""
        run = self.run
        step = run.open_step("researcher", subtask.title, subtask.complexity, self._research_tier(subtask), subtask.number)
        evidence = self._evidence(step, " ".join([subtask.question, *subtask.gaps]))
        evidence = with_web(evidence, self.found, subtask.web)
        ask = f"Question: {subtask.question}\nThe whole request: {run.turn.user_text[:600]}"
        if subtask.gaps:
            ask += "\nThe reviewer said these were missing:\n" + prompts.data_block("review", "\n".join(subtask.gaps))
        messages = [{"role": "system", "content": prompts.RESEARCHER_PROMPT},
                    {"role": "user", "content": (evidence.text + "\n\n" + ask).strip()}]
        return subtask, step, messages, evidence.tags

    def _ask(self, subtask: SubtaskWork, step, messages: list[dict], tags: set[str]) -> dict:
        return run_step(self.run, step, messages, lambda text: prompts.parse_findings(text, tags), escalate=True)

    def _keep(self, subtask: SubtaskWork, step, answer: dict) -> None:
        # Another round ADDS to what was found: a weaker second answer must not throw the first away.
        known = {f["text"] for f in subtask.findings}
        subtask.findings = [*subtask.findings, *(f for f in answer["findings"] if f["text"] not in known)][:MAX_FINDINGS]
        subtask.missing, subtask.checked, subtask.researched_on = answer["missing"], False, step.tier
        step.notes.append(f"{len(answer['findings'])} finding(s). Sources: {self._source_names(answer['findings'])}.")
        self.run.close_step(step, finished_status(step))

    def _source_names(self, findings: list[dict]) -> str:
        web = {str(r["number"]) for r in self.found.web.values()}
        names = {"general": "general knowledge", "memory": "memory", "project": "project", "chat": "this chat"}
        found = [("web" if tag in web else names.get(tag, "documents")) for f in findings for tag in f["sources"]]
        return ", ".join(dict.fromkeys(found)) or "none"

    # ---------- review ----------

    def _needs_review(self) -> bool:
        if len(self.subtasks) > 1:
            return True
        outside = {"general"} | {str(r["number"]) for r in self.found.web.values()}
        return not all(tag in outside for f in self.subtasks[0].findings for tag in f["sources"])

    def _review(self, state: State) -> State:
        run, settings = self.run, self.run.settings
        if not self._needs_review():
            return {"todo": []}
        run.check()
        complexity = max((s.complexity for s in self.subtasks), key=[Complexity.LOW, Complexity.MEDIUM, Complexity.HIGH].index)
        step = run.open_step("reviewer", "Check the findings", complexity, tier_for("reviewer", complexity, settings))
        documents = "\n\n".join(dict.fromkeys(filter(None, (self._evidence(step, s.question).documents for s in self.subtasks))))
        findings = "\n\n".join(f"Subtask {s.number}: {s.title}\n{findings_text(s)}" for s in self.subtasks)
        about = "The request IS about the user's own documents or memories." if self.about_mine else (
            "The request is NOT about the user's documents: they are not needed to answer it.")
        content = "\n\n".join(filter(None, [documents, prompts.data_block("findings", findings), about,
                                            "Request:\n" + run.turn.user_text]))
        messages = [{"role": "system", "content": prompts.REVIEWER_PROMPT}, {"role": "user", "content": content}]
        verdict = run_step(run, step, messages, prompts.parse_review)
        for subtask in self.subtasks:
            subtask.checked, subtask.gaps = True, []
        gaps = [] if verdict["pass"] else verdict["gaps"]
        if not self.about_mine and all(s.findings for s in self.subtasks):
            # In code: missing documents never fail a task that does not need documents.
            gaps = [g for g in gaps if not _NOT_FOUND_IN_MATERIAL.search(g["gap"])]
        flagged = []
        for gap in gaps:
            index = (gap["subtask"] or 1) - 1
            index = index if 0 <= index < len(self.subtasks) else 0
            self.subtasks[index].gaps.append(gap["gap"])
            flagged.append(index)
        flagged = sorted(set(flagged))
        again: list[int] = []
        if flagged:
            why = "; ".join(g["gap"] for g in gaps)
            affordable = settings.agent_max_model_calls_per_task - run.calls >= len(flagged) + 1
            in_time = run.seconds_left() >= MIN_SECONDS_FOR_LOOP or settings.agent_local_only
            if self.loops < settings.agent_max_review_loops and affordable and in_time:
                self.loops += 1
                again = flagged
                step.notes.append(f"Sent back to research (round {self.loops}): {safe_short(why, 200)}")
            else:
                step.notes.append("Accepted with gaps: " + safe_short(why, 200))
        run.close_step(step, finished_status(step))
        return {"todo": again}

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
                for step in list(self.run.open_steps):
                    self.run.close_step(step, "cancelled" if stop.kind == "cancelled" else "failed", stop.reason)
                return {}

        return inner

    def events(self) -> Iterator[tuple[str, dict]]:
        graph = StateGraph(State)
        graph.add_node("plan_step", self._guarded(self._plan))
        graph.add_node("research_step", self._guarded(self._research))
        graph.add_node("review_step", self._guarded(self._review))
        graph.add_edge(START, "plan_step")
        graph.add_conditional_edges("plan_step", lambda s: END if self.stopped else "research_step", ["research_step", END])

        def after_research(state: State) -> str:
            # after the last allowed loop there is no second review
            done = self.loops and self.loops >= self.run.settings.agent_max_review_loops
            return END if self.stopped or done else "review_step"

        graph.add_conditional_edges("research_step", after_research, ["review_step", END])
        graph.add_conditional_edges(
            "review_step", lambda s: "research_step" if not self.stopped and s.get("todo") else END, ["research_step", END]
        )
        yield from graph.compile().stream({}, stream_mode="custom", config={"recursion_limit": 50})


def findings_text(subtask: SubtaskWork) -> str:
    labels = {"general": "(General knowledge)", "memory": "(Memory)", "project": "(Project)", "chat": "(this chat)"}
    lines = [f"- {f['text']} " + "".join(labels.get(tag, f"[{tag}]") for tag in f["sources"]) for f in subtask.findings]
    if subtask.missing:
        lines.append("Not found: " + "; ".join(subtask.missing))
    return "\n".join(lines) or "(nothing was found)"
