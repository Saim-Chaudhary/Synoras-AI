"""When to offer Task mode (it is never started by itself).

A message is offered when the complexity classifier rates it High AND it has at least two
parts. Both checks are rules: no model call.
"""

import re

from app.routing.classifier import HARD_CUES, MEDIUM_CUES, Rating
from app.routing.types import Complexity

_SPLIT = re.compile(r"\?|;|\.\s|\n|\band then\b|\band also\b|\bthen\b|\balso\b|\band\b", re.IGNORECASE)
_QUESTION = re.compile(r"^\s*(what|how|why|which|when|who|where|can|could|should|is|are|does|do)\b", re.IGNORECASE)
_CUES = [re.compile(pattern, re.IGNORECASE) for _, pattern in HARD_CUES + MEDIUM_CUES]
MIN_PART_WORDS = 3


def parts(text: str) -> int:
    """How many pieces of the message ask for something on their own."""
    count = 0
    for piece in _SPLIT.split(text):
        if len(piece.split()) < MIN_PART_WORDS:
            continue
        if _QUESTION.search(piece) or any(cue.search(piece) for cue in _CUES):
            count += 1
    return count


def suggest_task(rating: Rating, text: str) -> bool:
    return rating.level is Complexity.HIGH and parts(text) >= 2
