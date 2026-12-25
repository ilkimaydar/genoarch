"""Injectable time. The orchestrator never reads the wall clock itself: a caller passes a ``Clock``.

``FakeClock`` makes timeouts, leases and backoff testable without sleeping. ``SystemClock`` is the only place that touches real time
and is never a default.
"""
from __future__ import annotations

import re
import time
from datetime import datetime, timedelta, timezone
from typing import Protocol

_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
_ISO = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})(?:\.([0-9]{1,6}))?Z")


def iso_utc(epoch_s: float) -> str:
    """Format seconds since the Unix epoch as ``YYYY-MM-DDTHH:MM:SS.mmmZ`` (millisecond resolution, UTC)."""
    millis = int(round(epoch_s * 1000))
    moment = _EPOCH + timedelta(milliseconds=millis)
    return f"{moment:%Y-%m-%dT%H:%M:%S}.{millis % 1000:03d}Z"


def parse_iso_utc(text: str) -> float:
    """Parse ``YYYY-MM-DDTHH:MM:SS[.ffffff]Z`` into seconds since the Unix epoch; raise ValueError for any other shape."""
    match = _ISO.fullmatch(text) if isinstance(text, str) else None
    if match is None:
        raise ValueError("expected an ISO-8601 UTC time such as 2026-12-23T10:00:00.000Z")
    year, month, day, hour, minute, second = (int(g) for g in match.groups()[:6])
    micro = int((match.group(7) or "0").ljust(6, "0"))
    moment = datetime(year, month, day, hour, minute, second, micro, tzinfo=timezone.utc)
    return (moment - _EPOCH) / timedelta(seconds=1)


class Clock(Protocol):
    """Source of time and of waiting."""

    def now(self) -> float:
        """Seconds since the Unix epoch."""

    def sleep(self, seconds: float) -> None:
        """Wait for ``seconds``."""


class SystemClock:
    """Real time. Pass it explicitly; nothing in this package defaults to it."""

    def now(self) -> float:
        return time.time()

    def sleep(self, seconds: float) -> None:
        time.sleep(seconds)


class FakeClock:
    """Manual clock: ``sleep`` and ``advance`` move time forward and record the request, nothing really waits."""

    def __init__(self, start: float | str = "2026-12-23T10:00:00.000Z") -> None:
        self._now = parse_iso_utc(start) if isinstance(start, str) else float(start)
        self.sleeps: list[float] = []

    def now(self) -> float:
        return self._now

    def advance(self, seconds: float) -> None:
        """Move time forward; negative steps are refused so that time never runs backwards."""
        if seconds < 0:
            raise ValueError("a clock cannot move backwards")
        self._now += seconds

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.advance(max(0.0, seconds))
