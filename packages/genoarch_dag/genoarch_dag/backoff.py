"""Capped exponential backoff with deterministic jitter (A10 section 2.4).

A10: ``delay = min(2 ** attempt * 5 s, 300 s) * jitter(0.5, 1.5)``, and an upstream ``Retry-After`` overrides the computed delay.
Jitter here is derived from a SHA-256 of a caller-supplied key and the attempt number, so a replayed run waits the same times.
``retry_after_cap_s`` is this package's own safety bound (UNVERIFIED as a platform value): a huge ``Retry-After`` is clamped, not obeyed.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass


@dataclass(frozen=True)
class BackoffPolicy:
    """Backoff parameters; the defaults are A10's."""

    base_s: float = 5.0
    cap_s: float = 300.0
    jitter_low: float = 0.5
    jitter_high: float = 1.5
    retry_after_cap_s: float = 3600.0

    def __post_init__(self) -> None:
        if not (self.base_s > 0 and self.cap_s > 0):
            raise ValueError("base_s and cap_s must be positive")
        if not (0 < self.jitter_low <= self.jitter_high):
            raise ValueError("jitter bounds must satisfy 0 < low <= high")
        if self.retry_after_cap_s < 0:
            raise ValueError("retry_after_cap_s must not be negative")

    def jitter(self, key: str, attempt: int) -> float:
        """Deterministic factor in ``[jitter_low, jitter_high)`` for this key and attempt."""
        raw = hashlib.sha256(f"{key}|{attempt}".encode("utf-8")).digest()
        unit = int.from_bytes(raw[:8], "big") / float(2**64)
        return self.jitter_low + (self.jitter_high - self.jitter_low) * unit

    def delay(self, attempt: int, *, key: str, retry_after_s: float | None = None) -> float:
        """Seconds to wait after failed attempt number ``attempt`` (1-based). A valid ``Retry-After`` replaces the computed delay."""
        if isinstance(attempt, bool) or not isinstance(attempt, int) or attempt < 1:
            raise ValueError("attempt must be an integer >= 1")
        if retry_after_s is not None and retry_after_s >= 0:
            return min(float(retry_after_s), self.retry_after_cap_s)
        return min(float(2**attempt) * self.base_s, self.cap_s) * self.jitter(key, attempt)
