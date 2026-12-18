"""Checks in code on what the model suggests for a project (decisions A73). No database, no model.

The model is asked to follow rules, but a prompt is only a request. These checks are the guarantee:

  1. evidence    the quote must really be in a message that was analysed (the message is found by
                 code, the model never says which one)
  2. task_done   only for a real task of the project, and only when the USER's own words say it is
                 finished or working, with no "not yet / still / need to" in the same sentence and
                 a word of the task in the user's message
  3. names       every name and number in a suggestion must also be in the chat
  4. secrets     a suggestion or quote with a password, key or card number is dropped
  5. short       one short sentence, never code
  6. no repeats  a suggestion that looks like a pending, rejected or accepted one, or like an
                 existing task or fact, is dropped; a rejected idea never comes back (hash)
"""

import hashlib
import re
from dataclasses import dataclass
from difflib import SequenceMatcher

from app.memory import guard as words_guard
from app.memory import profile, safety

PAYLOAD_WORDS_MAX = 35
FACT_WORDS_MIN = 3  # a decision, tool or solution is a sentence, not one word
PAYLOAD_CHARS_MAX = 220
EVIDENCE_MIN_CHARS = 12
SIMILAR_WORDS = 0.6  # share of the words two texts have in common
SIMILAR_TEXT = 0.85
CONTAINED = 0.66  # share of the shorter text's words that the other text has too


@dataclass(frozen=True)
class Msg:
    message_id: int
    sender: str  # "user" or "assistant"
    text: str  # already without code blocks


# ---------- what the model is shown ----------

_FENCE = re.compile(r"```.*?```", re.DOTALL)
_OPEN_FENCE = re.compile(r"```.*$", re.DOTALL)
CODE_OMITTED = "[code omitted]"
SECRET_HIDDEN = "[message hidden: it contains a secret]"


def strip_code(text: str) -> str:
    """Code blocks are never sent to the model and never stored: they are long, and often hold secrets."""
    text = _FENCE.sub(CODE_OMITTED, text)
    return _OPEN_FENCE.sub(CODE_OMITTED, text).strip()


def prepare_message(message_id: int, sender: str, text: str, max_chars: int = 1500) -> Msg:
    """What the model may read of one message."""
    if safety.secret_in(text):
        return Msg(message_id, sender, SECRET_HIDDEN)
    return Msg(message_id, sender, strip_code(text)[:max_chars])


# ---------- evidence ----------

_QUOTE_EDGES = " \t\r\n\"'“”‘’`.…"


def normalize(text: str) -> str:
    text = text.lower().replace("’", "'").replace("“", '"').replace("”", '"')
    return " ".join(text.split())


def clean_quote(evidence: str) -> str:
    return " ".join(evidence.replace("…", " ").strip(_QUOTE_EDGES).split())


def find_evidence(evidence: str, messages: list[Msg]) -> Msg | None:
    """The first message that really contains the quote (word for word, capitals and spacing ignored)."""
    quote = normalize(clean_quote(evidence))
    if len(quote) < EVIDENCE_MIN_CHARS:
        return None
    for message in messages:
        if message.text in (CODE_OMITTED, SECRET_HIDDEN):
            continue
        if quote in normalize(message.text):
            return message
    return None


# ---------- one short sentence, no code, no secrets ----------


def clean_payload(text: str) -> str | None:
    """One short plain sentence, or None if there is nothing safe to keep."""
    if "```" in text or CODE_OMITTED in text or SECRET_HIDDEN in text:
        return None
    text = text.replace("`", "")
    text = " ".join(text.split())
    if safety.secret_in(text) or _looks_like_code(text):
        return None
    sentence = re.split(r"(?<=[.!?])\s+(?=[A-Z])", text)[0].strip()
    if len(sentence) > PAYLOAD_CHARS_MAX or len(sentence.split()) > PAYLOAD_WORDS_MAX:
        return None  # a long text is not "one short sentence": drop it instead of cutting it in half
    if len(sentence) < 6:
        return None
    return sentence


_CODE_SHAPES = re.compile(r"[{}]|;\s*$|\bdef \w+\(|\bfunction\b\s*\w*\(|=>|\bimport \w+|\bSELECT\b.+\bFROM\b|</?\w+>", re.IGNORECASE)


def _looks_like_code(text: str) -> bool:
    return bool(_CODE_SHAPES.search(text))


# ---------- is it the user's own ----------

_DONE = re.compile(
    r"\b(done|finished|completed?|works|working|worked|created|built|fixed|passed|passing|ready|success(?:ful(?:ly)?)?|deployed|"
    r"merged|implemented|set up|running|runs|installed|configured|all good|looks good|solved|resolved)\b",
    re.IGNORECASE,
)
# Anything that says "not finished": checked in the same sentence as the finished word.
_NOT_DONE = re.compile(
    r"\b(not|no|never|yet|still|need to|needs to|have to|has to|will|going to|gonna|should|later|tomorrow|todo|to do|next|"
    r"trying|try|started|start|starting|begin|began|beginning|halfway|in progress|working on|wip|unfinished|incomplete|"
    r"almost|partly|partially|error|errors|bug|bugs|fail|fails|failed|failing|broken|issue|issues|plan|planning|want to|"
    r"if|once|when|before|after i|want|maybe|might|could)\b|n't|n’t",
    re.IGNORECASE,
)
_GENERIC = set(words_guard.words("build create make write add implement setup do finish complete task work")) | {"set", "up"}
_SENTENCES = re.compile(r"(?<=[.!?])\s+|\n+")


def user_confirms_done(task_title: str, evidence: str, user_message: str) -> bool:
    """The user's own message says this task is finished or working.

    The words that count are in the sentence that holds the quote: it must have a "finished" word and
    none of "not / yet / still / will / need to ...". A word of the task must be in that sentence or
    in the same message, so "tables are created and working" does not finish "Build login page"."""
    quote = normalize(clean_quote(evidence))
    sentences = [s for s in _SENTENCES.split(user_message) if s.strip()] or [user_message]
    holding = [s for s in sentences if quote in normalize(s) or normalize(s) in quote] or [evidence]
    sentence = " ".join(holding)
    if not _DONE.search(sentence) or _NOT_DONE.search(sentence):
        return False
    wanted = {w for w in words_guard.content_words(task_title) if w not in _GENERIC} or words_guard.content_words(task_title)
    said = words_guard.content_words(user_message)
    return any(words_guard._known(w, said) for w in wanted)


# ---------- names and numbers come from the chat ----------


def names_from_chat(payload: str, texts: list[str]) -> bool:
    """Every name and number in the suggestion is in the chat or in the task titles."""
    return profile.only_from_facts(payload, texts)


# ---------- repeats ----------


def content_hash(kind: str, payload: str, task_id: int | None = None) -> str:
    """The same idea gives the same hash. A task_done is about one task, whatever the words."""
    if kind == "task_done" and task_id is not None:
        key = f"task_done|{task_id}"
    else:
        key = f"{kind}|{' '.join(sorted(words_guard.content_words(payload)))}"
    return hashlib.sha256(key.encode()).hexdigest()


def _distinct(text: str) -> set[str]:
    """The words that carry the meaning: no grammar words and no words every project sentence has."""
    words = words_guard.content_words(text)
    return {w for w in words if w not in words_guard._COMMON_STEMS} or words


def similar(a: str, b: str) -> bool:
    """Say the same thing in other words. A false "yes" only drops a suggestion, so it leans to yes."""
    words_a, words_b = _distinct(a), _distinct(b)
    if words_a and words_b:
        shared = len(words_a & words_b)
        if shared / len(words_a | words_b) >= SIMILAR_WORDS:
            return True
        if shared >= 2 and shared / min(len(words_a), len(words_b)) >= CONTAINED:
            return True  # one says everything the other says (and a little more)
    return SequenceMatcher(None, normalize(a), normalize(b)).ratio() >= SIMILAR_TEXT


def repeats(payload: str, others: list[str]) -> bool:
    return any(similar(payload, other) for other in others)
