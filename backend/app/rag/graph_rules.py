"""Plain rules about entity names, with no model: what must never be merged, and what is not worth keeping.

Similarity measures how CLOSE two names are, not whether they mean the same: "with users" and
"without users" look almost identical. These rules run before any merge. When unsure they keep
two entities apart, because a wrong merge is much harder to undo than a duplicate (decisions A42).
"""

import re

NEGATIONS = {"no", "not", "non", "without", "never", "lack", "missing", "cannot"}
OPPOSITES = [
    ("with", "without"), ("increase", "decrease"), ("increased", "decreased"), ("high", "low"),
    ("good", "poor"), ("good", "bad"), ("internal", "external"), ("online", "offline"),
    ("input", "output"), ("before", "after"), ("positive", "negative"), ("minimum", "maximum"),
    ("success", "failure"), ("successful", "failed"), ("public", "private"), ("local", "remote"),
    ("manual", "automatic"), ("formative", "summative"), ("qualitative", "quantitative"),
]
NEGATIVE_PREFIXES = ("un", "non", "in", "im", "ir", "dis")

# Words that on their own say nothing about a document.
GENERIC = {
    "a", "an", "and", "the", "this", "that", "these", "those", "it", "its", "of", "or", "to", "in",
    "on", "for", "is", "are", "be", "other", "some", "many", "more", "such", "one", "two",
    "thing", "things", "item", "items", "example", "examples", "information", "data", "section",
    "page", "figure", "table", "question", "answer", "introduction", "conclusion", "way", "ways",
    "part", "parts", "type", "types", "kind", "list", "text", "document", "chapter",
}


def _words(name: str) -> list[str]:
    return re.findall(r"[a-z0-9.]+", name.casefold())


def _negated(a: set[str], b: set[str]) -> bool:
    """One side has a word that is the negative of a word on the other side (usable / unusable)."""
    return any(prefix + word in b for word in a for prefix in NEGATIVE_PREFIXES if len(word) > 3)


def never_merge(first: str, second: str) -> bool:
    """True when two names must stay two entities, however similar their embeddings are."""
    a, b = _words(first), _words(second)
    if a == b:
        return False
    set_a, set_b = set(a), set(b)
    # 1. one single word that also appears inside the longer name: "machine" / "metro ticket machine"
    for short, long in ((a, b), (b, a)):
        if len(short) == 1 and len(long) > 1 and short[0].rstrip("s") in {w.rstrip("s") for w in long}:
            return True
    # 2. a negation on one side only, or opposite words
    if (set_a & NEGATIONS) != (set_b & NEGATIONS):
        return True
    if any((x in set_a - set_b and y in set_b - set_a) or (y in set_a - set_b and x in set_b - set_a) for x, y in OPPOSITES):
        return True
    if _negated(set_a - set_b, set_b - set_a) or _negated(set_b - set_a, set_a - set_b):
        return True
    # 3. different numbers: "WCAG 2.0" / "WCAG 2.1", "Phase 1" / "Phase 2"
    digits = lambda words: {w.strip(".") for w in words if any(c.isdigit() for c in w)}  # noqa: E731
    return digits(a) != digits(b)


def is_generic(name: str, entity_type: str) -> bool:
    """Not worth a place in the graph: type Other, too short, or only filler words.
    Short names written in capitals (UX, AI, HCI) are acronyms and are kept."""
    if entity_type == "Other":
        return True
    stripped = name.strip()
    if re.fullmatch(r"[A-Z][A-Z0-9&/.-]{1,7}", stripped):
        return False
    words = _words(stripped)
    return len(stripped) < 3 or not words or all(w in GENERIC or w.isdigit() for w in words)
