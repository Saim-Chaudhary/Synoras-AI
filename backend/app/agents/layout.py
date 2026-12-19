"""The shape of a Task mode answer (decisions A97).

The model writes the text. CODE does the parts that must be right:
  * which layout is asked for (a build or plan request is always a "plan");
  * the "Sources" list, built from what was really used, so no link can be invented;
  * a check that the headings are there (stream.py asks the model once to repair them);
  * the task list behind "Create project with N tasks".
"""

import re

from app.agents.prompts import DATA_RULE, find_json

TASKS_MARK = "<<<TASKS>>>"
PLAN_HEADINGS = ("Goal and scope", "Architecture", "Tech choices", "Milestones", "Risks", "First steps")
GENERAL = "(General knowledge)"
CLOSING = "Want to work on this as a project? Use the button below to create it with these tasks."
MIN_TASKS, MAX_TASKS = 3, 10

_PLAN_REQUEST = re.compile(
    r"\b(create|build|make|develop|design|start)\b[^.?!\n]{0,60}?\b(project|app|application|tool|system|website|"
    r"platform|service|bot|analy[sz]er|sniffer|dashboard|library|game|extension|api)\b"
    r"|\bproject (plan|roadmap)\b|\bplan (to|for) (build|make|creat|develop)",
    re.IGNORECASE | re.DOTALL,
)
_ABOUT_MINE = re.compile(
    r"\b(my|our) (\w+ )?(document|file|pdf|notes?|memory|memories|report|upload)|\b(document|file|pdf)s?\b|"
    r"\battached\b|\buploaded\b|\bremember\b|\babout me\b",
    re.IGNORECASE,
)
_EXAMPLE = {"plan": "plan", "compare": "comparison", "explain": "explanation", "research": "research"}

LABEL_RULE = (
    "- Label where each statement or bullet comes from: [3] for a numbered source, (Memory), (Project), "
    "or (General knowledge). Only use numbers that are listed.\n"
)


def is_plan_request(text: str) -> bool:
    return bool(_PLAN_REQUEST.search(text))


def about_my_material(text: str) -> bool:
    """Did the user point at their own documents or memories? Only then may "not found" be said."""
    return bool(_ABOUT_MINE.search(text))


def responder_rules(kind: str, refers: bool) -> str:
    rules = (
        "You are the response agent. Write the final answer to the user's request from the research findings "
        "below. Add your own general knowledge where it helps.\n"
        "- NEVER refuse, and never answer that you lack information, for a request to build, plan, explain or "
        "compare something. No document is needed: give a useful, concrete answer.\n" + LABEL_RULE
    )
    if refers:
        rules += "- The user pointed at their own documents or memories: say plainly what you could not find IN THEM.\n"
    else:
        rules += "- Do not mention missing documents, material or findings.\n"
    if kind == "plan":
        headings = ", ".join(f"'## {n}. {name}'" for n, name in enumerate(PLAN_HEADINGS, start=1))
        rules += (
            "- Layout: first line '# Project plan: <name>', then a one-line summary, then these numbered headings "
            f"in this order: {headings}. Short bullets. Use a small table only to compare options. Under 450 words.\n"
            f"- After the plan, write a line with only {TASKS_MARK} and then this JSON with 5 to 10 tasks: "
            '{"project_name": "...", "tasks": [{"title": "...", "description": "one line"}]}\n'
        )
    else:
        rules += (
            "- Layout: first line '# <title>', then a short summary, then '##' headings with bullets. Never one "
            "long block of text. Under 450 words.\n"
        )
    return rules + "- Do not write a 'Sources' section and no closing offer: they are added automatically.\n- " + DATA_RULE


class HideTasks:
    """Passes the streamed text on, and hides everything from TASKS_MARK on."""

    def __init__(self) -> None:
        self.held = ""
        self.hidden = False

    def feed(self, piece: str) -> str:
        if self.hidden:
            return ""
        self.held += piece
        if TASKS_MARK in self.held:
            self.hidden = True
            return self.held.split(TASKS_MARK)[0]
        # keep back only what could be the start of the mark
        keep = next((n for n in range(len(TASKS_MARK) - 1, 0, -1) if self.held.endswith(TASKS_MARK[:n])), 0)
        out, self.held = self.held[: len(self.held) - keep], self.held[len(self.held) - keep :]
        return out

    def flush(self) -> str:
        out, self.held = ("" if self.hidden else self.held), ""
        return out


def split_answer(text: str) -> tuple[str, dict | None]:
    """(the visible answer, the task JSON). A Sources section the model wrote anyway is removed."""
    body, _, tail = text.partition(TASKS_MARK)
    body = re.sub(r"\n#{1,4}[ \t]*(\d+\.[ \t]*)?Sources\b.*\Z", "", body, flags=re.DOTALL | re.IGNORECASE)
    body = re.sub(r"\n```(json)?\s*$", "", body.rstrip())
    return body.strip(), find_json(tail) if tail else None


def missing_structure(kind: str, body: str) -> list[str]:
    headings = [h.strip().lower() for h in re.findall(r"^#{1,4}[ \t]+(.+)$", body, re.MULTILINE)]
    if kind == "plan":
        missing = [] if any(h.startswith("project plan") for h in headings) else ["the title 'Project plan: ...'"]
        return missing + [name for name in PLAN_HEADINGS if not any(name.lower() in h for h in headings)]
    return [] if len(headings) >= 2 else ["a title and headings"]


def repair_prompt(kind: str, body: str, missing: list[str]) -> list[dict]:
    wanted = ", ".join(PLAN_HEADINGS) if kind == "plan" else "a title and clear '##' headings"
    title = "'# Project plan: <name>'" if kind == "plan" else "'# <title>'"
    system = (
        f"You are the response agent. Rewrite the answer so it starts with {title} and has these headings: {wanted}. "
        f"It is missing: {', '.join(missing)}. Keep the facts and their source labels. Reply with the answer only."
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": body}]


_LABELLED = re.compile(r"\((general knowledge|memory|project)\)|\[\d+\]", re.IGNORECASE)
_NOT_A_CLAIM = re.compile(r"not (found|mentioned|say|stated)|could not (be )?f", re.IGNORECASE)


def label_general(body: str) -> str:
    """Every bullet carries a label: one without a source number is, as far as anyone can check,
    general knowledge."""
    body = re.sub(r"\[(general knowledge|memory|project)\]", lambda m: f"({m.group(1).capitalize()})", body, flags=re.IGNORECASE)
    lines = []
    for line in body.split("\n"):
        bullet = re.match(r"^\s*([-*+]|\d+\.)\s+\S", line)
        if bullet and not _LABELLED.search(line) and not _NOT_A_CLAIM.search(line) and not line.rstrip().endswith(":"):
            line = f"{line.rstrip()} {GENERAL}"
        lines.append(line)
    return "\n".join(lines)


def cited(web: list[dict], body: str) -> list[dict]:
    """The pages the answer refers to. If it cites none, all pages that were read."""
    numbers = {int(n) for n in re.findall(r"\[(\d+)\]", body)}
    return [r for r in web if r["number"] in numbers] or web


def _link_text(text: str) -> str:
    return re.sub(r"[\[\]<>|]", " ", text).strip()


def sources_section(documents: list, web: list[dict], memory: bool, project: bool, general: bool) -> str:
    lines = []
    for source in documents:
        page = f", page {source.page_no}" if source.page_no else ""
        lines.append(f"- Document [{source.number}]: {source.file_name}{page}")
    for result in web:
        url = result["url"].replace("(", "%28").replace(")", "%29").replace(" ", "%20")
        lines.append(f"- Web [{result['number']}]: [{_link_text(result['title'])}]({url}) ({result['domain']})")
    if memory:
        lines.append("- Memory: what Synoras remembers about you")
    if project:
        lines.append("- Project: the notes of this project")
    if general or not lines:
        lines.append("- General knowledge: from the model itself, not checked against a source")
    return "## Sources\n\n" + "\n".join(lines)


def _clean_task(title: object, description: object = "") -> dict | None:
    if not isinstance(title, str):
        return None
    title = re.sub(r"\((general knowledge|memory|project)\)|\[\d+\]|\*\*|`", "", title, flags=re.IGNORECASE)
    title = " ".join(title.split()).strip(" .:-")
    if len(title) < 3:
        return None
    description = " ".join(description.split())[:300] if isinstance(description, str) else ""
    return {"title": title[:150], "description": description}


def plan_of(data: dict | None, body: str, request: str) -> dict | None:
    """The project name and tasks. From the model's JSON; if that is missing or cut off, from the
    bullets under "First steps" and "Milestones"."""
    tasks = []
    for item in (data or {}).get("tasks") or []:
        if isinstance(item, dict):
            task = _clean_task(item.get("title"), item.get("description", ""))
            if task:
                tasks.append(task)
    if len(tasks) < MIN_TASKS:
        for name in ("First steps", "Milestones"):
            section = re.search(rf"^#{{1,4}}[^\n]*{name}[^\n]*\n(.*?)(?=^#{{1,4}}\s|\Z)", body, re.MULTILINE | re.DOTALL | re.IGNORECASE)
            for line in re.findall(r"^\s*(?:[-*+]|\d+\.)\s+(.+)$", section.group(1) if section else "", re.MULTILINE):
                task = _clean_task(line)
                if task:
                    tasks.append(task)
    unique = list({t["title"].lower(): t for t in tasks}.values())[:MAX_TASKS]
    if len(unique) < MIN_TASKS:
        return None
    name = (data or {}).get("project_name")
    title = re.search(r"^#\s*Project plan:\s*(.+)$", body, re.MULTILINE | re.IGNORECASE)
    name = name if isinstance(name, str) and name.strip() else (title.group(1) if title else request)
    return {"project_name": " ".join(name.split()).strip("*`# ")[:150], "tasks": unique, "project_id": None}
