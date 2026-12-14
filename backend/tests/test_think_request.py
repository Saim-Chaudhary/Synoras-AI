"""What the app really asks Ollama for, and the OLLAMA_DEBUG_TIMING line.

The Ollama client is faked, so nothing is sent anywhere and no database is used.
"""

import logging
from contextlib import nullcontext
from types import SimpleNamespace

import ollama
import pytest

from app.core.config import Settings
from app.models.chat import DEFAULT_TITLE
from app.rag import extraction_llm
from app.routing.model_client import StreamedReply
from app.routing.types import Tier
from app.services import title_service

SETTINGS = Settings(_env_file=None, ollama_model="local-test")
QUESTION = [{"role": "user", "content": "my secret question"}]


@pytest.fixture
def requests(monkeypatch):
    """Replace the Ollama client's chat(); collect what it was asked."""
    sent = []

    def fake_chat(self, **request):
        sent.append(request)
        content = '{"entities": [], "relations": []}' if request.get("format") else "Secret answer"
        return iter(
            [
                ollama.ChatResponse(message={"role": "assistant", "content": content}, done=False),
                ollama.ChatResponse(
                    message={"role": "assistant", "content": ""},
                    done=True,
                    done_reason="stop",
                    load_duration=2_000_000_000,
                    prompt_eval_count=7,
                    eval_count=3,
                ),
            ]
        )

    monkeypatch.setattr(ollama.Client, "chat", fake_chat)
    return sent


def test_streamed_chat_asks_for_no_thinking(requests):
    assert "".join(StreamedReply(Tier.LOCAL, QUESTION, SETTINGS)) == "Secret answer"
    assert requests[0]["think"] is False and requests[0]["stream"] is True


def test_title_generation_asks_for_no_thinking(requests):
    chat = SimpleNamespace(title=DEFAULT_TITLE)
    db = SimpleNamespace(
        get=lambda *_: chat, scalar=lambda *_: 1, add=lambda *_: None, commit=lambda: None
    )
    turn = SimpleNamespace(chat_id=1, user_text="hi")

    title_service.make_title(lambda: nullcontext(db), turn, SETTINGS, reply_id=1)

    assert chat.title == "Secret answer"
    assert [request["think"] for request in requests] == [False]


def test_structured_extraction_asks_for_no_thinking(requests):
    extraction_llm.build_extractor(Tier.LOCAL, SETTINGS).invoke([("human", "some text")])
    assert requests[0]["think"] is False


def test_timing_line_is_off_by_default(requests, caplog):
    "".join(StreamedReply(Tier.LOCAL, QUESTION, SETTINGS))
    assert "Ollama timing" not in caplog.text


def test_timing_line_has_numbers_and_no_message_text(requests, caplog):
    settings = SETTINGS.model_copy(update={"ollama_debug_timing": True})
    with caplog.at_level(logging.WARNING):
        "".join(StreamedReply(Tier.LOCAL, QUESTION, settings))

    (line,) = [r.getMessage() for r in caplog.records if "Ollama timing" in r.getMessage()]
    for expected in ("think=False", "load=2.00s", "prompt_tokens=7", "output_tokens=3", "visible_chars=13"):
        assert expected in line
    assert "first_text=-" not in line
    assert "secret" not in line.lower()
