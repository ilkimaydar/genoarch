"""Selective-prediction arithmetic: Clopper-Pearson bounds, the reliability-bin table of S01 section 8, and fixed-sequence selection.

S01 section 8 gives a table (threshold on the top-1 posterior, proceed rate, risk, one-sided 95% upper bound) computed from the published
reliability bins; `selective_table` reproduces it from `web/data/eval_reliability.json`. Those bins come from the headline evaluation, in which
the case's own paper is in the index, so the numbers are inflated. Any use of them must carry the strict pair from `constants.EVIDENCE_PAIR`
(disease top-1 0.232 strict against 0.613 headline). They are not used as a default gate by this package.
"""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

from . import constants as C


def _log_pmf(i: int, n: int, p: float) -> float:
    if p <= 0.0:
        return 0.0 if i == 0 else -math.inf
    if p >= 1.0:
        return 0.0 if i == n else -math.inf
    return math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * math.log(p) + (n - i) * math.log1p(-p)


def binom_cdf(k: int, n: int, p: float) -> float:
    """P(X <= k) for X binomial(n, p)."""
    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    logs = [_log_pmf(i, n, p) for i in range(k + 1)]
    top = max(logs)
    return 0.0 if top == -math.inf else min(1.0, math.exp(top) * sum(math.exp(x - top) for x in logs))


def clopper_pearson_upper(failures: int, n: int, confidence: float = C.BOUND_CONFIDENCE) -> float:
    """One-sided upper confidence bound on a failure rate after `failures` in `n` cases: the p at which P(X <= failures) falls to 1 - confidence."""
    if n <= 0 or failures >= n:
        return 1.0
    lo, hi = failures / n, 1.0
    for _ in range(80):
        mid = (lo + hi) / 2.0
        if binom_cdf(failures, n, mid) > 1.0 - confidence:
            lo = mid
        else:
            hi = mid
    return hi


def selective_table(bins: Sequence[Mapping[str, Any]], thresholds: Sequence[float]) -> list[dict[str, float]]:
    """Rows `{threshold, proceed_rate, risk, upper_bound}` from reliability bins `{bin: [lo, hi], n, accuracy}`.

    A case proceeds when its bin starts at or above the threshold; risk is 1 minus accuracy among the cases that proceed, with the correct
    count rounded to a whole number per bin."""
    total = sum(int(b["n"]) for b in bins)
    rows = []
    for threshold in thresholds:
        kept = [b for b in bins if b["bin"][0] >= threshold - 1e-9]
        n = sum(int(b["n"]) for b in kept)
        wrong = sum(int(b["n"]) - round(float(b["accuracy"]) * int(b["n"])) for b in kept)
        rows.append({
            "threshold": float(threshold), "proceed_rate": n / total if total else 0.0, "risk": wrong / n if n else 0.0,
            "upper_bound": clopper_pearson_upper(wrong, n),
        })
    return rows


def best_proceed_rate(rows: Sequence[Mapping[str, float]], budget: float) -> float:
    """The largest proceed rate among rows whose upper bound is within `budget` (0.0 when none is)."""
    return max((r["proceed_rate"] for r in rows if r["upper_bound"] <= budget), default=0.0)


def fixed_sequence_stop(counts: Sequence[tuple[int, int]], budget: float, confidence: float = C.BOUND_CONFIDENCE) -> int:
    """Fixed-sequence testing over settings ordered strictest to loosest: `counts[j] = (proceeded, miscovered)`. Returns how many leading
    settings are accepted, stopping before the first one whose upper bound on miscoverage among proceeded cases exceeds `budget`."""
    for j, (proceeded, miscovered) in enumerate(counts):
        if clopper_pearson_upper(miscovered, proceeded, confidence) > budget:
            return j
    return len(counts)
