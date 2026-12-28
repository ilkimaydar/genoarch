"""S01-12: a latency benchmark with an injected clock.

The library never reads a clock: the caller passes `clock`, a function returning seconds (for example the standard library monotonic clock, or a fake clock in a
test). The result lists per-call milliseconds, so the same fake clock gives the same report. A real run measures only the machine it ran on; the
spec leaves browser latency and the cost of 50-draw marginalisation UNVERIFIED and nothing here changes that.
"""
from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class LatencyReport:
    """Per-call latencies in milliseconds and their summary (median, nearest-rank 95th percentile)."""

    label: str
    repeats: int
    samples_ms: tuple[float, ...]

    @property
    def median_ms(self) -> float:
        ordered = sorted(self.samples_ms)
        mid = len(ordered) // 2
        return ordered[mid] if len(ordered) % 2 else (ordered[mid - 1] + ordered[mid]) / 2

    @property
    def p95_ms(self) -> float:
        ordered = sorted(self.samples_ms)
        return ordered[max(0, math.ceil(0.95 * len(ordered)) - 1)]

    @property
    def max_ms(self) -> float:
        return max(self.samples_ms)

    def to_dict(self) -> dict[str, Any]:
        return {
            "label": self.label, "repeats": self.repeats, "median_ms": round(self.median_ms, 3), "p95_ms": round(self.p95_ms, 3),
            "max_ms": round(self.max_ms, 3), "samples_ms": [round(s, 3) for s in self.samples_ms],
        }


def time_calls(fn: Callable[[], Any], *, label: str, repeats: int, clock: Callable[[], float], warmup: int = 0) -> LatencyReport:
    """Call `fn` `warmup` times unrecorded, then `repeats` times, timing each call with `clock`."""
    if repeats < 1:
        raise ValueError("repeats must be at least 1")
    for _ in range(warmup):
        fn()
    samples = []
    for _ in range(repeats):
        start = clock()
        fn()
        samples.append((clock() - start) * 1000.0)
    return LatencyReport(label=label, repeats=repeats, samples_ms=tuple(samples))
