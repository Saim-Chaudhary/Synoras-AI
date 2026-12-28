"""A small "at most N times per hour" counter (round 1 testing: BUG-08).

It lives in the memory of the server process: enough for one server, and it starts empty
again after a restart.
"""

from collections import deque
from datetime import timedelta
from threading import Lock

from app.core import clock

WINDOW = timedelta(hours=1)
MAX_KEYS = 10_000  # stops the table itself from growing without end


class HourlyLimit:
    def __init__(self):
        self._times: dict[str, deque] = {}
        self._lock = Lock()

    def allow(self, key: str, limit: int) -> bool:
        """Count one try for this key. False when it already had `limit` in the last hour."""
        now = clock.now()
        with self._lock:
            if len(self._times) >= MAX_KEYS:
                self._times = {k: t for k, t in self._times.items() if t and now - t[-1] < WINDOW}
            times = self._times.setdefault(key, deque())
            while times and now - times[0] >= WINDOW:
                times.popleft()
            if len(times) >= limit:
                return False
            times.append(now)
            return True

    def reset(self) -> None:
        with self._lock:
            self._times.clear()


register_attempts = HourlyLimit()
