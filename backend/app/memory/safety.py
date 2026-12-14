"""Two safety rules that run before a model is involved (decisions A49, A50).

secret_in(): a message with a password, key or card number is never kept and never even sent
to a model for extraction.

opposite(): two statements that differ by a negation or an opposite word ("likes tea" and "does
not like tea", "with" and "without") are never treated as the same fact. They become a conflict,
and the user decides. A simple word check is deliberately used instead of a model: it cannot be
talked out of it.
"""

import re

from app.memory import guard

# Whole-word markers. Contractions are expanded first, so "doesn't" becomes "does not".
NEGATORS = {"not", "no", "never", "none", "nothing", "without", "non", "nobody", "neither", "nor", "cannot"}
# Each pair: one side in one statement and the other side in the other = opposite.
ANTONYMS = [
    ("like", "dislike"), ("likes", "dislikes"), ("liked", "disliked"),
    ("love", "hate"), ("loves", "hates"), ("loved", "hated"),
    ("with", "without"), ("always", "never"), ("enjoy", "avoid"), ("enjoys", "avoids"),
    ("prefer", "avoid"), ("prefers", "avoids"), ("start", "stop"), ("started", "stopped"),
    ("married", "single"), ("vegetarian", "nonvegetarian"), ("allowed", "forbidden"),
    ("can", "cannot"), ("is", "isnt"), ("has", "hasnt"), ("have", "havent"),
]

_WORD = re.compile(r"[a-z']+")


def _words(text: str) -> set[str]:
    lowered = text.lower().replace("’", "'")
    lowered = re.sub(r"\b(\w+)n't\b", r"\1 not", lowered)
    lowered = lowered.replace("can't", "can not").replace("won't", "will not")
    return set(_WORD.findall(lowered))


def opposite(a: str, b: str) -> bool:
    words_a, words_b = _words(a), _words(b)
    if bool(words_a & NEGATORS) != bool(words_b & NEGATORS):
        return True
    for left, right in ANTONYMS:
        if (left in words_a and right in words_b) or (right in words_a and left in words_b):
            return True
    return False


# Words that say something changed.
CHANGE_WORDS = {"now", "instead", "over", "anymore", "moved", "switched", "changed"}
_FILLER = {"the", "user", "users", "a", "an", "is", "are", "of", "in", "at", "to", "s", "their", "user's"}


def changes_something(old: str, new: str) -> bool:
    """Is `new` more than `old` said again? Embeddings call "lives in Lahore" and "lives in
    Karachi" nearly identical, so before confirming without a model the words are compared:
    a swapped word, a new name or number, or a word that announces a change."""
    old_words, new_words = _words(old) - _FILLER, _words(new) - _FILLER
    if (old_words - new_words) and (new_words - old_words):
        return True
    if (new_words - old_words) & CHANGE_WORDS:
        return True
    # A name or number that the old text does not have, even in long form ("FYP" = "final year project").
    known = set(guard.words(old))
    return any(set(guard.words(n)) - known for n in re.findall(r"\b(?:[A-Z][A-Za-z0-9+#]*|\d+)\b", new) if n != "The")


# ---------- secrets ----------

_KEYWORD = re.compile(
    r"\b(pass(word|wd|code)?|pwd|pin|secret|api[ _-]?key|access[ _-]?key|token|cvv|cvc|private key)\b"
    r"[^\n]{0,15}?(\bis\b|\bare\b|=|:)\s*\S+",
    re.IGNORECASE,
)
_KEY_SHAPES = re.compile(
    r"(\b(sk|gsk|pk|rk|ghp|gho|ghs|xox[abp]|akia|aiza)[-_]?[A-Za-z0-9_\-]{16,}\b"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|\beyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]{8,})"
)
_LONG_TOKEN = re.compile(r"\b[A-Za-z0-9_\-]{32,}\b")
_CARD = re.compile(r"(?<![\d])(?:\d[ -]?){13,19}(?![\d])")


def _luhn(digits: str) -> bool:
    total = 0
    for index, char in enumerate(reversed(digits)):
        value = int(char)
        if index % 2 == 1:
            value = value * 2 - 9 if value * 2 > 9 else value * 2
        total += value
    return total % 10 == 0


def secret_in(text: str) -> bool:
    if _KEYWORD.search(text) or _KEY_SHAPES.search(text):
        return True
    for token in _LONG_TOKEN.findall(text):
        # a long mix of letters AND digits looks like a key; a long plain word or number does not
        if any(c.isdigit() for c in token) and any(c.isalpha() for c in token):
            return True
    for match in _CARD.finditer(text):
        digits = re.sub(r"\D", "", match.group())
        if 13 <= len(digits) <= 19 and _luhn(digits):
            return True
    return False
