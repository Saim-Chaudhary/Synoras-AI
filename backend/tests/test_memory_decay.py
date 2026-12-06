"""The decay maths and the two safety rules. Pure: no database, no clock, no model."""

import math
from datetime import datetime, timedelta, timezone

import pytest

from app.core.config import Settings
from app.memory import decay
from app.memory.safety import opposite, secret_in

NOW = datetime(2026, 6, 1, tzinfo=timezone.utc)
SETTINGS = Settings(_env_file=None)


def ago(days: float) -> datetime:
    return NOW - timedelta(days=days)


def test_default_rates():
    assert decay.rates(SETTINGS) == {"stable": 0.001, "slow": 0.005, "fast": 0.03}
    assert SETTINGS.memory_threshold == 0.5


@pytest.mark.parametrize(
    "kind, days", [("fast", 23.1), ("slow", 138.6), ("stable", 693.1)]
)
def test_half_lives(kind, days):
    rate = decay.rates(SETTINGS)[kind]
    assert decay.half_life_days(rate) == pytest.approx(days, abs=0.1)
    assert decay.confidence(rate, ago(days), NOW) == pytest.approx(0.5, abs=0.001)


def test_confidence_is_one_when_just_confirmed_and_never_above_one():
    assert decay.confidence(0.03, NOW, NOW) == 1.0
    assert decay.confidence(0.03, NOW + timedelta(days=5), NOW) == 1.0  # a clock a little behind


def test_confidence_is_exp_of_rate_times_days():
    assert decay.confidence(0.005, ago(100), NOW) == pytest.approx(math.exp(-0.5))


def test_threshold_crossing_per_type():
    # fast: 23.1 days, slow: 138.6, stable: 693.1
    assert not decay.needs_check(0.03, ago(23), NOW, 0.5)
    assert decay.needs_check(0.03, ago(24), NOW, 0.5)
    assert not decay.needs_check(0.005, ago(138), NOW, 0.5)
    assert decay.needs_check(0.005, ago(139), NOW, 0.5)
    assert not decay.needs_check(0.001, ago(693), NOW, 0.5)
    assert decay.needs_check(0.001, ago(694), NOW, 0.5)


def test_days_until_check():
    assert decay.days_until_check(0.03, ago(10), NOW, 0.5) == pytest.approx(13.1, abs=0.1)
    assert decay.days_until_check(0.03, ago(30), NOW, 0.5) == 0.0


def test_cutoffs_match_the_check_after_days():
    cuts = decay.cutoffs(SETTINGS, NOW)
    assert NOW - cuts["fast"] == timedelta(days=decay.check_after_days(0.03, 0.5))
    assert cuts["stable"] < cuts["slow"] < cuts["fast"]


def test_type_order_asks_stable_first():
    assert decay.TYPE_ORDER["stable"] < decay.TYPE_ORDER["slow"] < decay.TYPE_ORDER["fast"]


# ---------- secrets ----------


@pytest.mark.parametrize(
    "text",
    [
        "my password is hunter2",
        "the pin is 1234",
        "my card number is 4111 1111 1111 1111",
        "4111-1111-1111-1111",
        "use the key sk-abcdefghijklmnopqrstuvwx",
        "token: ghp_abcdefghijklmnopqrstuvwxyz0123456789",
        "-----BEGIN RSA PRIVATE KEY-----",
        "api key = a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6e7f8",
    ],
)
def test_secrets_are_found(text):
    assert secret_in(text)


@pytest.mark.parametrize(
    "text",
    [
        "I live in Lahore",
        "I forgot my password again",
        "My phone number is 03001234567",
        "I am studying for exam 2026-12-10",
        "The user prefers dark mode",
        "order number 1234567890123",  # 13 digits but not a card (fails the Luhn check)
    ],
)
def test_normal_text_is_not_a_secret(text):
    assert not secret_in(text)


# ---------- negation and opposites ----------


@pytest.mark.parametrize(
    "a, b",
    [
        ("The user likes tea", "The user does not like tea"),
        ("The user likes tea", "The user dislikes tea"),
        ("The user eats meat", "The user doesn't eat meat"),
        ("The user works with Python", "The user works without Python"),
        ("The user loves cricket", "The user hates cricket"),
        ("The user is always late", "The user is never late"),
    ],
)
def test_opposites(a, b):
    assert opposite(a, b) and opposite(b, a)


@pytest.mark.parametrize(
    "a, b",
    [
        ("The user likes tea", "The user likes green tea"),
        ("The user lives in Lahore", "The user lives in Karachi"),  # a model decides this one
        ("The user does not like tea", "The user does not like coffee"),
    ],
)
def test_not_opposites(a, b):
    assert not opposite(a, b)
