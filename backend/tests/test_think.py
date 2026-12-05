"""Thinking is switched off for Ollama, and think tags are stripped as a safety net."""

import httpx
import ollama
import pytest
from langchain_core.messages import AIMessageChunk

from app.core.config import Settings
from app.routing.model_client import StreamedReply, build_model, to_call_error
from app.routing.think_filter import ThinkFilter, strip_think
from app.routing.types import Tier

SETTINGS = Settings(_env_file=None, ollama_model="local-test")


def test_ollama_is_built_with_thinking_off():
    assert build_model(Tier.LOCAL, SETTINGS).reasoning is False


@pytest.mark.parametrize(
    "raw, clean",
    [
        ("<think>secret</think>\n\nHello", "Hello"),
        ("<think></think>Hello", "Hello"),
        ("Hello</think> there", "Hello there"),  # only a closing tag
        ("<think>never closed", ""),
        ("a < b and <thing>", "a < b and <thing>"),  # ordinary text is kept
        ("ends with <th", "ends with <th"),
    ],
)
def test_strip_think(raw, clean):
    assert strip_think(raw) == clean


@pytest.mark.parametrize("size", [1, 2, 3, 5, 8])
def test_a_tag_cut_into_pieces_is_still_removed(size):
    raw = "<think>hidden words</think>\nVisible answer"
    filter_ = ThinkFilter()
    shown = "".join(filter_.feed(raw[i : i + size]) for i in range(0, len(raw), size))
    assert shown + filter_.flush() == "Visible answer"


def test_streamed_local_reply_has_no_think_text():
    class FakeModel:
        def stream(self, messages):
            for piece in ["<thi", "nk>plan</th", "ink>", "Hi ", "there"]:
                yield AIMessageChunk(content=piece)

    reply = StreamedReply(
        Tier.LOCAL, [{"role": "user", "content": "hi"}], SETTINGS, factory=lambda *_: FakeModel()
    )
    assert "".join(reply) == "Hi there"
    assert reply.result.text == "Hi there"


@pytest.mark.parametrize(
    "error", [httpx.ReadTimeout("slow"), ollama.ResponseError("not enough memory", 500)]
)
def test_slow_or_too_big_local_model_counts_as_unavailable(error):
    assert to_call_error(error, Tier.LOCAL, SETTINGS).kind == "unavailable"
