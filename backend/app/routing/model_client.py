"""Calls one of the three model tiers and returns the answer, time and cost (SRS FR-21, SI-4, SI-5).

  Tier.LOCAL         Ollama on this machine
  Tier.SMALL_CLOUD   Groq
  Tier.STRONG_CLOUD  OpenRouter (it speaks the OpenAI protocol, so we use langchain-openai)

Retry rule (FR-21): if a cloud provider cannot be reached, or answers with a server error,
we retry up to 2 times. A rate-limit error is NOT retried: on a free plan the only fix is to wait.
The LangChain clients would retry rate limits on their own, so we set their retries to 0 and
do the retrying here, where it is easy to see.
"""

import logging
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass

import groq
import httpx
import ollama
import openai
from langchain_groq import ChatGroq
from langchain_ollama import ChatOllama
from langchain_openai import ChatOpenAI

from app.core.config import Settings, get_settings
from app.routing.pricing import estimate_cost
from app.routing.think_filter import ThinkFilter, strip_think
from app.routing.types import ModelCallError, Tier

logger = logging.getLogger(__name__)

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
MAX_OUTPUT_TOKENS = 2048  # reasoning models spend tokens "thinking", so leave room
REQUEST_TIMEOUT_SECONDS = 60
MAX_RETRIES = 2  # FR-21
RETRY_BASE_DELAY_SECONDS = 1.0
RETRYABLE_KINDS = {"unreachable", "server_error"}


@dataclass(frozen=True)
class ModelResult:
    text: str
    model: str
    tier: Tier
    seconds: float
    tokens_in: int | None
    tokens_out: int | None
    estimated_cost_usd: float | None
    actual_cost_usd: float | None
    usage_estimated: bool = False  # True when the provider sent no token counts and we guessed


def model_name_for(tier: Tier, settings: Settings) -> str:
    return {
        Tier.LOCAL: settings.ollama_model,
        Tier.SMALL_CLOUD: settings.groq_model,
        Tier.STRONG_CLOUD: settings.openrouter_model,
    }[tier]


def build_model(tier: Tier, settings: Settings):
    """Create the LangChain chat model for a tier, or explain what is missing in .env."""
    if tier is Tier.LOCAL:
        if not settings.ollama_model:
            raise ModelCallError(
                "not_configured",
                "Local model not configured: Ollama is not installed yet. "
                "Install it, pull a model, and set OLLAMA_MODEL in backend/.env.",
                tier,
            )
        return ChatOllama(
            model=settings.ollama_model,
            base_url=settings.ollama_base_url,
            num_predict=MAX_OUTPUT_TOKENS,
            reasoning=False,  # thinking OFF: slower, and small models spend all their tokens on it
            client_kwargs={"timeout": settings.ollama_timeout_seconds},
        )

    if tier is Tier.SMALL_CLOUD:
        key = settings.groq_api_key.get_secret_value()
        if not key or not settings.groq_model:
            raise ModelCallError(
                "not_configured", "Set GROQ_API_KEY and GROQ_MODEL in backend/.env.", tier
            )
        return ChatGroq(
            model=settings.groq_model,
            api_key=key,
            max_retries=0,
            timeout=REQUEST_TIMEOUT_SECONDS,
            max_tokens=MAX_OUTPUT_TOKENS,
        )

    key = settings.openrouter_api_key.get_secret_value()
    if not key or not settings.openrouter_model:
        raise ModelCallError(
            "not_configured", "Set OPENROUTER_API_KEY and OPENROUTER_MODEL in backend/.env.", tier
        )
    return ChatOpenAI(
        model=settings.openrouter_model,
        api_key=key,
        base_url=OPENROUTER_BASE_URL,
        max_retries=0,
        timeout=REQUEST_TIMEOUT_SECONDS,
        max_tokens=MAX_OUTPUT_TOKENS,
        stream_usage=True,  # ask for the token counts at the end of a streamed answer
    )


def limit_output(model, tier: Tier, max_tokens: int | None):
    """A copy of the model that writes at most `max_tokens` (Task mode, so that several calls fit
    in a free plan's tokens per minute). Groq's gpt-oss models are also told to think less.
    A test's fake model has no model_copy and is used as it is."""
    if max_tokens is None or not hasattr(model, "model_copy"):
        return model
    changes: dict = {"num_predict" if tier is Tier.LOCAL else "max_tokens": max_tokens}
    if tier is Tier.SMALL_CLOUD and "gpt-oss" in str(getattr(model, "model_name", "")):
        changes["reasoning_effort"] = "low"
    return model.model_copy(update=changes)


def to_call_error(error: Exception, tier: Tier, settings: Settings) -> ModelCallError:
    """Turn any library exception into a ModelCallError with a plain message."""
    name = model_name_for(tier, settings)
    if isinstance(error, (groq.RateLimitError, openai.RateLimitError)):
        return ModelCallError(
            "rate_limited",
            f"Free limit reached for {name}. Wait a while and try again "
            "(free plans allow few requests per minute and per day).",
            tier,
        )
    if isinstance(error, (groq.AuthenticationError, openai.AuthenticationError)):
        return ModelCallError("auth", f"The API key for {name} was rejected. Check backend/.env.", tier)
    if isinstance(error, (groq.NotFoundError, openai.NotFoundError)):
        return ModelCallError(
            "model_not_found",
            f"The provider does not know the model '{name}'. Free models get removed: "
            "pick another one and change it in backend/.env.",
            tier,
        )
    if isinstance(
        error,
        (groq.APIConnectionError, groq.APITimeoutError, openai.APIConnectionError, openai.APITimeoutError),
    ):
        return ModelCallError("unreachable", f"Could not reach the provider for {name}.", tier)
    if isinstance(error, (groq.APIStatusError, openai.APIStatusError)) and error.status_code >= 500:
        return ModelCallError("server_error", f"The provider for {name} had an error.", tier)
    if isinstance(error, httpx.ConnectError) and tier is Tier.LOCAL:
        return ModelCallError(
            "unavailable",
            f"Local model not available: cannot connect to Ollama at {settings.ollama_base_url}. "
            "Install Ollama and start it.",
            tier,
        )
    # The local model is there but cannot answer: too slow, or (status 500) it does not fit in
    # the computer's memory. "unavailable" lets the next tier up answer instead.
    if tier is Tier.LOCAL and (
        isinstance(error, httpx.TimeoutException)
        or (isinstance(error, ollama.ResponseError) and error.status_code >= 500)
    ):
        return ModelCallError(
            "unavailable",
            f"Local model '{name}' could not answer (too slow, or not enough free memory).",
            tier,
        )
    if isinstance(error, ollama.ResponseError) and error.status_code == 404:
        return ModelCallError(
            "model_not_found",
            f"Ollama does not have the model '{name}'. Run: ollama pull {name}",
            tier,
        )
    return ModelCallError("other", f"Model call failed ({type(error).__name__}): {error}", tier)


def _text_of(response) -> str:
    return (response.text or "").strip()


def _log_local_timing(settings, model, response, total: float, first: float | None, visible: int) -> None:
    """One line about a local reply, only when OLLAMA_DEBUG_TIMING is on. Never any message text.

    Ollama has no separate count of thinking tokens: output_tokens includes them. Many output
    tokens for a few visible characters means the model was thinking.
    """
    if not settings.ollama_debug_timing:
        return
    data = getattr(response, "response_metadata", None) or {}

    def seconds(value: float | None) -> str:
        return "-" if value is None else f"{value:.2f}s"

    def from_ns(key: str) -> str:  # Ollama sends its durations in nanoseconds
        return seconds(data[key] / 1e9 if data.get(key) is not None else None)

    # warning, not debug: the app sets up no logging, so anything lower would not be printed
    logger.warning(
        "Ollama timing: model=%s think=%s first_text=%s total=%s load=%s prompt_time=%s "
        "prompt_tokens=%s output_tokens=%s visible_chars=%s",
        settings.ollama_model,
        getattr(model, "reasoning", None),
        seconds(first),
        seconds(total),
        from_ns("load_duration"),
        from_ns("prompt_eval_duration"),
        data.get("prompt_eval_count", "-"),
        data.get("eval_count", "-"),
        visible,
    )


def call_model(
    tier: Tier,
    prompt: str | list,
    settings: Settings | None = None,
    *,
    factory: Callable | None = None,
    sleep: Callable[[float], None] = time.sleep,
    max_tokens: int | None = None,
) -> ModelResult:
    """Send one prompt (text, or a list of {"role", "content"} messages) to a tier.

    Raises ModelCallError when it cannot be answered. (`factory` is looked up when the function
    runs, not when it is defined, so tests can swap in a fake model.)
    """
    settings = settings or get_settings()
    model = limit_output((factory or build_model)(tier, settings), tier, max_tokens)
    started = time.perf_counter()

    for attempt in range(MAX_RETRIES + 1):
        try:
            response = model.invoke(prompt)
            break
        except ModelCallError:
            raise
        except Exception as error:
            call_error = to_call_error(error, tier, settings)
            if call_error.kind not in RETRYABLE_KINDS or attempt == MAX_RETRIES:
                raise call_error from error
            sleep(RETRY_BASE_DELAY_SECONDS * 2**attempt)

    seconds = round(time.perf_counter() - started, 3)
    text = _text_of(response)
    if tier is Tier.LOCAL:
        text = strip_think(text)
        _log_local_timing(settings, model, response, seconds, None, len(text))
    if not text:
        raise ModelCallError(
            "other",
            "The model returned an empty answer (it may have used all its tokens thinking). "
            "Try again.",
            tier,
        )

    usage = getattr(response, "usage_metadata", None) or {}
    tokens_in = usage.get("input_tokens")
    tokens_out = usage.get("output_tokens")
    name = model_name_for(tier, settings)
    cost = estimate_cost(name, tokens_in, tokens_out, local=tier is Tier.LOCAL)
    return ModelResult(
        text=text,
        model=name,
        tier=tier,
        seconds=seconds,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        estimated_cost_usd=cost.estimated_usd,
        actual_cost_usd=cost.actual_usd,
    )


# ---------------------------------------------------------------------------------------
# Streaming: the answer arrives piece by piece (SRS FR-3, PER-2)
# ---------------------------------------------------------------------------------------


def _estimate_tokens(characters: int) -> int:
    """A rough guess (about 4 characters per token) for providers that send no token counts."""
    return max(1, round(characters / 4))


class StreamedReply:
    """Runs one tier and hands out the answer piece by piece.

        reply = StreamedReply(Tier.SMALL_CLOUD, messages)
        for piece in reply:        # each piece is a bit of text, as the model writes it
            show(piece)
        reply.result               # time, tokens and cost: only filled in when the loop finished

    Rules (same as call_model, FR-21):
      * a missing key, an unreachable provider, a rate limit... raise ModelCallError;
      * if the provider cannot be reached or has a server error BEFORE the first piece arrived,
        we retry up to 2 times; once text has been shown, nothing is retried (the caller keeps
        the text so far in `reply.text`).
    """

    def __init__(
        self,
        tier: Tier,
        messages: list[dict],
        settings: Settings | None = None,
        *,
        factory: Callable | None = None,
        sleep: Callable[[float], None] = time.sleep,
        max_tokens: int | None = None,
    ):
        self.max_tokens = max_tokens
        self.tier = tier
        self.messages = messages
        self.settings = settings or get_settings()
        self._factory = factory
        self._sleep = sleep
        self.text = ""  # everything received so far
        self.result: ModelResult | None = None
        self._started: float | None = None

    def partial_result(self) -> ModelResult:
        """A result for a reply that was cut short (stopped by the user, or the stream broke).
        The token counts are guessed from the text, because the provider never sent them."""
        seconds = round(time.perf_counter() - (self._started or time.perf_counter()), 3)
        tokens_in = _estimate_tokens(sum(len(str(m.get("content", ""))) for m in self.messages))
        tokens_out = _estimate_tokens(len(self.text))
        name = model_name_for(self.tier, self.settings)
        cost = estimate_cost(name, tokens_in, tokens_out, local=self.tier is Tier.LOCAL)
        return ModelResult(
            text=self.text.strip(),
            model=name,
            tier=self.tier,
            seconds=seconds,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            estimated_cost_usd=cost.estimated_usd,
            actual_cost_usd=cost.actual_usd,
            usage_estimated=True,
        )

    def __iter__(self) -> Iterator[str]:
        model = limit_output((self._factory or build_model)(self.tier, self.settings), self.tier, self.max_tokens)
        started = self._started = time.perf_counter()
        full = None  # the chunks added together: the token counts are at the end of it
        first = None  # seconds until the first visible piece

        for attempt in range(MAX_RETRIES + 1):
            stream = None
            full = None
            # Only the local tier needs the think filter (see think_filter.py).
            think = ThinkFilter() if self.tier is Tier.LOCAL else None
            try:
                stream = iter(model.stream(self.messages))
                for chunk in stream:
                    full = chunk if full is None else full + chunk
                    piece = think.feed(chunk.text) if think else chunk.text
                    if piece:
                        if first is None:
                            first = time.perf_counter() - started
                        self.text += piece
                        yield piece
                rest = think.flush() if think else ""
                if rest:
                    self.text += rest
                    yield rest
                break
            except ModelCallError:
                raise
            except Exception as error:
                call_error = to_call_error(error, self.tier, self.settings)
                if self.text or call_error.kind not in RETRYABLE_KINDS or attempt == MAX_RETRIES:
                    raise call_error from error
                self._sleep(RETRY_BASE_DELAY_SECONDS * 2**attempt)
            finally:
                close = getattr(stream, "close", None)
                if close:
                    close()  # stop the provider from writing more if we stopped listening

        seconds = round(time.perf_counter() - started, 3)
        text = self.text.strip()
        if self.tier is Tier.LOCAL:  # before the empty check: an all-thinking answer must show up too
            _log_local_timing(self.settings, model, full, seconds, first, len(text))
        if not text:
            raise ModelCallError(
                "other",
                "The model returned an empty answer (it may have used all its tokens thinking). "
                "Try again.",
                self.tier,
            )

        usage = (getattr(full, "usage_metadata", None) or {}) if full is not None else {}
        tokens_in = usage.get("input_tokens")
        tokens_out = usage.get("output_tokens")
        estimated = False
        if tokens_in is None or tokens_out is None:
            tokens_in = _estimate_tokens(sum(len(str(m.get("content", ""))) for m in self.messages))
            tokens_out = _estimate_tokens(len(text))
            estimated = True

        name = model_name_for(self.tier, self.settings)
        cost = estimate_cost(name, tokens_in, tokens_out, local=self.tier is Tier.LOCAL)
        self.result = ModelResult(
            text=text,
            model=name,
            tier=self.tier,
            seconds=seconds,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            estimated_cost_usd=cost.estimated_usd,
            actual_cost_usd=cost.actual_usd,
            usage_estimated=estimated,
        )
