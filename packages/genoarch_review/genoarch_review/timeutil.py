"""Small, clock-free helpers over the UTC time strings the package uses (`YYYY-MM-DDTHH:MM:SS[.f]Z`, checked by `genoarch_prov`)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from genoarch_prov import parse_utc_timestamp

__all__ = ["add_days", "format_utc", "seconds_between", "to_datetime"]


def to_datetime(at: str) -> datetime:
    """A timezone-aware datetime for a UTC time string; anything else is a ValueError."""
    parts = parse_utc_timestamp(at)
    if parts is None:
        raise ValueError("expected a real UTC time written YYYY-MM-DDTHH:MM:SS[.f]Z")
    year, month, day, hour, minute, second, micro = parts
    return datetime(year, month, day, hour, minute, second, micro, tzinfo=timezone.utc)


def format_utc(value: datetime) -> str:
    """`YYYY-MM-DDTHH:MM:SSZ` for a datetime (microseconds are written only when they are not zero)."""
    value = value.astimezone(timezone.utc)
    return value.strftime("%Y-%m-%dT%H:%M:%S") + (f".{value.microsecond:06d}" if value.microsecond else "") + "Z"


def add_days(at: str, days: int) -> str:
    return format_utc(to_datetime(at) + timedelta(days=days))


def seconds_between(start: str, end: str) -> float:
    """Seconds from `start` to `end` (negative when `end` is earlier)."""
    return (to_datetime(end) - to_datetime(start)).total_seconds()
