"""Checks in code on what a model wants to remember (decisions A69). No database and no model.

The extraction model is asked to follow rules, but a prompt is only a request. These checks are
the guarantee:

  1. evidence   the model must quote the user's words that state the fact. The quote has to be
                in the user's NEW message (not in an assistant reply, not in an older message).
  2. no leaks   a word of the fact that appears in an assistant reply and in no user message
                came from the assistant: the fact is dropped. Numbers and names must be the
                user's own, and only a little rewording is allowed.
  3. not a fact a quote that sits in a question, a "what if" or quoted text is dropped.
  4. explicit   "remember that ..." is kept even when the model returns nothing for it: the
                user's own words are stored.
"""

import re
from dataclasses import dataclass

# Short words students use. They are expanded on both sides before words are compared.
ABBREVIATIONS = {
    "fyp": "final year project",
    "uni": "university",
    "sem": "semester",
    "cs": "computer science",
    "se": "software engineering",
    "cgpa": "gpa",
}
# Grammar words: they carry no fact.
STOP = set(
    "a an the and or but nor of in on at to for from with without by as is are am was were be been being has have had do does did "
    "will would can could should may might must shall that this these those it its he she they them their his her my your our "
    "me i you we us who whom which what when where why how there here than then so if not no yes also too very more most some "
    "any all about into over under up down out just only own same other another each every both between during after before "
    "s t re ve ll d m".split()
)
# Words a fact is usually written with ("The user prefers ...", "... is called ..."). They say
# nothing by themselves, so the model may add them.
COMMON = (
    "user person called name named live based come study studies student work job prefer like enjoy love hate dislike avoid use "
    "build building develop developing make making create project final year current currently now new main mainly mostly often "
    "usually plan planning interested interest favourite favorite want goal speak know learn learning play playing follow "
    "university semester degree language skill hobby game city town country food tool type kind title day week month take taking "
    "prepare preparing get getting go going".split()
)
MAX_NEW_WORDS = 2  # words in a fact that nobody said at all (a little rewording is fine)

_WORD = re.compile(r"[a-z0-9+#]+")
_SENSITIVE = re.compile(
    r"\b(password|passcode|pin|cvv|cvc|otp|card number|credit card|debit card|bank account|iban|api key|secret key|private key)\b",
    re.IGNORECASE,
)


def _expand(text: str) -> str:
    text = text.lower().replace("’", "'")
    text = re.sub(r"\bi'm\b|\bim\b", "i am", text)
    text = re.sub(r"\b(\w+)n't\b", r"\1 not", text)
    text = re.sub(r"'s\b", "", text)
    return re.sub(r"\b(" + "|".join(ABBREVIATIONS) + r")\b", lambda m: ABBREVIATIONS[m.group(1)], text)


def _stem(word: str) -> str:
    """Very rough: "lives", "living" and "lived" all become "liv"."""
    if len(word) > 4 and word.endswith("ies"):
        word = word[:-3] + "y"
    elif len(word) > 5 and word.endswith("ing"):
        word = word[:-3]
    elif len(word) > 4 and word.endswith("ed"):
        word = word[:-2]
    elif len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        word = word[:-1]
    return word[:-1] if len(word) > 3 and word.endswith("e") else word


def words(text: str) -> list[str]:
    return [_stem(w) for w in _WORD.findall(_expand(text))]


_COMMON_STEMS = {_stem(w) for w in COMMON}


def content_words(text: str) -> set[str]:
    """Stemmed words that carry meaning. Grammar words are removed BEFORE stemming: "same" is
    one, and its stem "sam" is also somebody's name."""
    return {_stem(w) for w in _WORD.findall(_expand(text)) if w not in STOP}


def _known(word: str, known: set[str]) -> bool:
    """"Pakistani" is supported by "Pakistan": one is the start of the other."""
    if word in known:
        return True
    return any(min(len(word), len(k)) >= 5 and (word.startswith(k) or k.startswith(word)) for k in known)


# ---------- where the quote sits ----------

# A dot ends a sentence only before a space: not inside "3.4" or "Node.js", and not after "Dr."
_SENTENCE_END = re.compile(r"(?<!\bDr\.)(?<!\bMr\.)(?<!\bMs\.)(?<!\bMrs\.)(?<!\bProf\.)(?<=[.!?])\s+|\n+")
_QUESTION_START = re.compile(
    r"^(what|who|which|where|why|how|when)\s+(is|are|am|was|were|do|does|did|can|could|would|will|should)\b"
    r"|^(do|does|did|can|could|would|is|are|am)\s+(you|i|it|my)\b"
    r"|^(what|who|which|why|how)\b.*\?"
)
_SUPPOSING = re.compile(r"^(and |but |so )?(if|what if|imagine|suppose|supposing|pretend|let us say|lets say|let's say|hypothetically)\b")
# Only a clear sign at the start, or "just kidding": "I moved to Karachi lol" is still a fact.
_JOKING = re.compile(r"^(lol|lmao|rofl|haha\w*|hehe\w*)\b|\bjust kidding\b|\bjk\b")
_QUOTED = re.compile(r"[\"“]([^\"“”]+)[\"”]")


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE_END.split(text) if s.strip()]


def _quote_in(evidence: str, message: str) -> bool:
    """The quote is in the message: word for word, or nearly (a close quote)."""
    quote, said = words(evidence), words(message)
    if not quote:
        return False
    if f" {' '.join(quote)} " in f" {' '.join(said)} ":
        return True
    present = set(said)
    return len(quote) >= 3 and sum(w in present for w in quote) / len(quote) >= 0.8


def _is_question(sentence: str, evidence: str) -> bool:
    lowered = sentence.lower()
    if _QUESTION_START.match(lowered):
        return True
    if not lowered.endswith("?"):
        return False
    # "I live in Lahore, where should I eat?" has a fact before the question.
    last_clause = re.split(r"[,;]| but | so ", lowered)[-1]
    return _quote_in(evidence, last_clause)


def not_a_statement(evidence: str, message: str) -> bool:
    """The quoted words are a question, a supposition, a joke or somebody's quoted text."""
    if any(len(q.split()) >= 4 and _quote_in(evidence, q) for q in _QUOTED.findall(message)):
        return True
    wanted = set(words(evidence))
    sentences = _sentences(message)
    if not sentences:
        return False
    sentence = max(sentences, key=lambda s: len(wanted & set(words(s))))
    if _SUPPOSING.match(sentence.lower()) or _JOKING.search(message.strip().lower()):
        return True
    return _is_question(sentence, evidence)


# ---------- "remember that ..." ----------

_EXPLICIT = re.compile(
    r"^(?:(?:hey|hi|ok|okay|and|also|so)[,!]?\s+)?(?:please[,]?\s+)?(?:(?:can|could|will) you\s+(?:please\s+)?)?"
    r"(?P<verb>remember|do not forget|don'?t forget|never forget|keep in mind|memori[sz]e|note|save)\b"
    r"(?:\s+this\b)?(?P<that>\s*[:,]|\s+that\b[:,]?)?\s*(?P<body>.*)$",
    re.IGNORECASE | re.DOTALL,
)
_NOT_A_FACT = re.compile(r"^(to|when|how|what|who|where|why|which|if|whether|me to|the time|that time|\?)\b", re.IGNORECASE)


@dataclass(frozen=True)
class Request:
    """An explicit request to remember. `body` is what should be remembered."""

    body: str


def explicit_request(message: str, earlier: list[str] | None = None) -> Request | None:
    """The first "remember that ..." in the message. With nothing after it ("remember that."),
    it points back: to the sentence before, or to the user's previous message."""
    sentences = _sentences(message.replace("’", "'"))
    for index, sentence in enumerate(sentences):
        found = _EXPLICIT.match(sentence)
        if not found:
            continue
        verb = found["verb"].lower()
        if verb in ("note", "save") and not found["that"]:
            continue  # "save this file", "note the difference"
        body = found["body"].strip().rstrip(".!?").strip()
        if _NOT_A_FACT.match(body) or body.lower() in ("me", "it", "this", "that"):
            if body.lower() not in ("it", "this", "that"):
                continue
            body = ""
        if not body:
            previous = sentences[:index] or _sentences((earlier or [""])[-1])
            body = previous[-1].rstrip(".!?").strip() if previous else ""
        elif verb in ("note", "keep in mind") and not re.search(r"\b(i|my|me|i'm|im)\b", body, re.IGNORECASE):
            continue  # "note that the function returns None" is about code, not about the user
        if body:
            return Request(body)
    return None


_VERBS = {"like": "likes", "love": "loves", "prefer": "prefers", "hate": "hates", "use": "uses", "study": "studies", "work": "works",
          "live": "lives", "play": "plays", "want": "wants", "need": "needs", "speak": "speaks", "know": "knows", "enjoy": "enjoys",
          "dislike": "dislikes"}


def third_person(body: str) -> str:
    """The user's own words as a memory: "my FYP is called Orbit" -> "The user's final year
    project (FYP) is called Orbit." """
    text = " ".join(body.split()).rstrip(".!?")
    text = re.sub(r"\bfyp\b", "final year project (FYP)", text, flags=re.IGNORECASE)
    for pattern, start in ((r"^my\s+", "The user's "), (r"^(i am|i'm|im)\s+", "The user is "), (r"^(i have|i've)\s+", "The user has ")):
        if re.match(pattern, text, re.IGNORECASE):
            text = start + re.sub(pattern, "", text, flags=re.IGNORECASE)
            break
    else:
        verb = re.match(r"^i\s+(\w+)\b", text, re.IGNORECASE)
        if verb and verb[1].lower() in _VERBS:
            text = "The user " + _VERBS[verb[1].lower()] + text[verb.end():]
        else:
            text = f"The user asked to remember: {text}"
    text = re.sub(r"\bI am\b", "they are", text)
    text = re.sub(r"\bI\b", "they", text)
    text = re.sub(r"\bmy\b", "their", text, flags=re.IGNORECASE)
    return text[:499] + "."


# ---------- the whole check ----------


def supported(fact: str, evidence: str, context: list[tuple[str, str]], asked: bool) -> bool:
    """May this fact be saved? context = (sender, text), oldest first, the user's new message
    last. `asked` = the new message is an explicit request to remember."""
    message = context[-1][1]
    from_user = [text for sender, text in context if sender == "user"]
    # An explicit request may point back ("remember that"); otherwise only the new message counts.
    sources = from_user if asked else [message]
    if not any(_quote_in(evidence, source) for source in sources):
        return False
    if not asked and not_a_statement(evidence, message):
        return False
    if _SENSITIVE.search(fact):
        return False
    said = set().union(*(content_words(t) for t in from_user))
    from_assistant = set().union(set(), *(content_words(t) for sender, t in context if sender != "user"))
    new = {w for w in content_words(fact) if w not in _COMMON_STEMS and not _known(w, said)}
    if new & from_assistant or len(new) > MAX_NEW_WORDS:
        return False
    # Names and numbers are never "rewording": they must be the user's own.
    for name in re.findall(r"\b(?:[A-Z][A-Za-z0-9+#]*|\d+)\b", fact):
        if any(w not in _COMMON_STEMS and not _known(w, said) for w in content_words(name)):
            return False
    return True


def covered(request: Request, facts: list[str]) -> bool:
    """Is what the user asked to remember already in one of the facts?"""
    wanted = {w for w in content_words(request.body) if w not in _COMMON_STEMS} or content_words(request.body)
    return any(sum(_known(w, content_words(f)) for w in wanted) >= max(1, 0.6 * len(wanted)) for f in facts)


def fallback_fact(request: Request) -> tuple[str, str, str] | None:
    """(text, type, category) made from the user's own words; None if it must not be kept."""
    if _SENSITIVE.search(request.body):
        return None
    lowered = _expand(request.body)
    if "my name" in lowered:
        return third_person(request.body), "stable", "identity"
    if re.search(r"\b(exam|deadline|tomorrow|today|tonight|this week|next week)\b", lowered):
        return third_person(request.body), "fast", "plan"
    return third_person(request.body), "slow", "project" if "project" in lowered else "other"
