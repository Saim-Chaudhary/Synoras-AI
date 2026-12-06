"""The decay maths of memory, with no database and no clock (decisions A48).

    confidence = exp(-rate * days since the user last confirmed the memory)

Each type of memory has its own rate: a name hardly changes (stable), a job or a taste changes
now and then (slow), "I am preparing for an exam this week" is stale in a month (fast).

The number is always computed from `last_confirmed_at`, never counted up by a job, so it is
right even if the daily job did not run, and running a job twice never decays twice.
Using a memory in an answer does NOT confirm it: only the user can (confirm, edit, restate).
"""

import math
from datetime import datetime, timedelta

from app.core.config import Settings

SECONDS_PER_DAY = 86400
TYPE_ORDER = {"stable": 0, "slow": 1, "fast": 2}  # the most valuable type is asked about first


def rates(settings: Settings) -> dict[str, float]:
    return {
        "stable": settings.memory_decay_stable,
        "slow": settings.memory_decay_slow,
        "fast": settings.memory_decay_fast,
    }


def days_since(last_confirmed_at: datetime, now: datetime) -> float:
    return max(0.0, (now - last_confirmed_at).total_seconds() / SECONDS_PER_DAY)


def confidence(rate: float, last_confirmed_at: datetime, now: datetime) -> float:
    return math.exp(-rate * days_since(last_confirmed_at, now))


def half_life_days(rate: float) -> float:
    """Days until the confidence is 50%."""
    return math.log(2) / rate


def check_after_days(rate: float, threshold: float) -> float:
    """Days after the last confirmation when the confidence drops to the threshold."""
    return -math.log(threshold) / rate


def days_until_check(rate: float, last_confirmed_at: datetime, now: datetime, threshold: float) -> float:
    """Days left before the memory needs a check (0 when it already does)."""
    return max(0.0, check_after_days(rate, threshold) - days_since(last_confirmed_at, now))


def needs_check(rate: float, last_confirmed_at: datetime, now: datetime, threshold: float) -> bool:
    return confidence(rate, last_confirmed_at, now) < threshold


def cutoffs(settings: Settings, now: datetime) -> dict[str, datetime]:
    """For each type: a memory last confirmed BEFORE this moment is below the threshold.
    The database compares against these, so one UPDATE finds every stale memory."""
    return {
        kind: now - timedelta(days=check_after_days(rate, settings.memory_threshold))
        for kind, rate in rates(settings).items()
    }
