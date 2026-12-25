"""The only two time helpers of the package. The gate never reads the wall clock unless the caller passes no `now`."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


def system_clock() -> datetime:
    """The current time in UTC. The gate, the amendment check and the log call this only when the caller passes no `now`."""
    return datetime.now(timezone.utc)


def aware_utc(moment: Any) -> datetime:
    """`moment` converted to UTC. Raises ValueError unless it is a timezone-aware datetime (a naive time is ambiguous, so it is refused)."""
    if not isinstance(moment, datetime) or moment.tzinfo is None or moment.utcoffset() is None:
        raise ValueError("the clock value must be a timezone-aware datetime")
    return moment.astimezone(timezone.utc)
