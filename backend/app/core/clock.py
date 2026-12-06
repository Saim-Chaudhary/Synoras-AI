"""The current time, in one place, so tests can set it (decisions A47).

Memory fades with time, and a test cannot wait 30 days. Code that needs "now" asks this module
(or, in an endpoint, depends on `get_now`), and a test replaces it with a fake clock.
"""

from datetime import datetime, timezone


def now() -> datetime:
    return datetime.now(timezone.utc)


def get_now() -> datetime:
    """FastAPI dependency. Looks `now` up when called, so a test that patches clock.now works."""
    return now()
