"""The note saved with a routing log row: why another tier answered, and similar remarks."""

from app.routing.types import Tier


def routing_note(
    planned: Tier, used: Tier, failures: list[str], extra: str | None = None, estimated: bool = False
) -> str | None:
    parts = []
    if failures:
        parts.append(f"Planned {planned.value}, answered by {used.value}. Unavailable: " + " | ".join(failures))
    if estimated:
        parts.append("Token counts estimated from the text length (the provider sent none).")
    if extra:
        parts.append(extra)
    return " ".join(parts) or None
