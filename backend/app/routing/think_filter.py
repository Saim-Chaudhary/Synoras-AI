"""Safety net: remove <think>...</think> text that a local "thinking" model may still write.

Thinking is already switched off for Ollama (reasoning=False in model_client.py). This is only
for a model or template that ignores that setting.

The tricky part is streaming: a tag can arrive cut in two pieces ("<thi" then "nk>"), so we keep
back the end of a piece when it could be the beginning of a tag.
"""

OPEN_TAG = "<think>"
CLOSE_TAG = "</think>"


def _partial_tag_length(text: str, tags: tuple[str, ...]) -> int:
    """How many characters at the END of `text` could be the start of one of the tags."""
    for length in range(min(len(text), max(map(len, tags)) - 1), 0, -1):
        if any(tag.startswith(text[-length:]) for tag in tags):
            return length
    return 0


class ThinkFilter:
    """Feed it the pieces of a streamed answer; it returns the text that may be shown."""

    def __init__(self):
        self._held = ""  # characters we cannot decide about yet
        self._inside = False  # True between <think> and </think>
        self._started = False  # True once something visible has been returned

    def feed(self, piece: str) -> str:
        text = self._held + piece
        self._held = ""
        shown = ""
        while text:
            # Inside a think block we only look for its end. Outside we look for both tags:
            # some models write only the closing tag.
            tags = (CLOSE_TAG,) if self._inside else (OPEN_TAG, CLOSE_TAG)
            found = [(text.find(tag), tag) for tag in tags if tag in text]
            if found:
                position, tag = min(found)
                if not self._inside:
                    shown += text[:position]
                self._inside = tag == OPEN_TAG
                text = text[position + len(tag) :]
                continue
            keep = _partial_tag_length(text, tags)
            if not self._inside:
                shown += text[: len(text) - keep]
            self._held = text[len(text) - keep :]
            break
        return self._trim_start(shown)

    def flush(self) -> str:
        """The answer is over: a held back "<th" was ordinary text after all."""
        rest = "" if self._inside else self._held
        self._held = ""
        return self._trim_start(rest)

    def _trim_start(self, text: str) -> str:
        """Drop the blank lines a removed think block leaves at the very start of an answer."""
        if not self._started:
            text = text.lstrip()
            self._started = bool(text)
        return text


def strip_think(text: str) -> str:
    """The same filter for a complete (not streamed) answer."""
    filter_ = ThinkFilter()
    return (filter_.feed(text) + filter_.flush()).strip()
