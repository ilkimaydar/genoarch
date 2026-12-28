"""Threshold selection for the S05 gate: Learn-then-Test fixed-sequence testing over a descending grid (S05 section 5), on synthetic or
caller-supplied calibration cases. Calibration on real reference data (S05 tasks T3 to T9) is not built here.

Selective risk at most alpha is the same as E[(error - alpha) x answered] <= 0, a bounded per-case loss, and the unit is the source article. Because
the spec leaves the finite-sample bound to task T8 ("Hoeffding or binomial type"), two are offered:

* `hoeffding`: the per-article mean of the loss (range 1) plus the Hoeffding term sqrt(ln(1/delta) / (2 n)); a step is accepted when that is at most 0.
  The loss is unconditional, so this is loose: it needs thousands of articles before any step is accepted.
* `binomial`: Clopper-Pearson (`genoarch_phenotyping.selective`, imported) on one answered case per article, the first in input order, so the articles
  are the independent units. Which case an article contributes is this package's pick (UNVERIFIED).

Steps run from the strictest threshold down and stop at the first one that is not accepted; the grid must therefore start where a test has power. If no
step is accepted the result is None and the gate has no threshold: it fails closed. Neither bound has been checked against real data.
"""
from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Sequence
from typing import Literal, Optional

from genoarch_phenotyping.selective import fixed_sequence_stop

from ._base import Strict

DELTA = 0.10  # S05 section 5: level delta = 0.10


class CalibrationCase(Strict):
    """One calibration case: its source article (the unit), the top-1 posterior, and whether the top-1 answer was wrong."""

    article: str
    confidence: float
    wrong: bool


class ThresholdStep(Strict):
    tau: float
    n_answered: int
    n_wrong: int
    bound: float
    accepted: bool


class ThresholdSelection(Strict):
    tau: Optional[float]
    method: Literal["hoeffding", "binomial"]
    alpha: float
    delta: float
    steps: list[ThresholdStep]


def _hoeffding_bound(cases: Sequence[CalibrationCase], tau: float, alpha: float, delta: float) -> float:
    """Upper confidence bound on E[(error - alpha) x answered] from per-article mean losses; accepted when it is at most 0."""
    per: dict[str, list[float]] = defaultdict(list)
    for c in cases:
        per[c.article].append(((1.0 if c.wrong else 0.0) - alpha) if c.confidence >= tau else 0.0)
    if not per:
        return math.inf
    losses = [math.fsum(v) / len(v) for v in per.values()]
    return math.fsum(losses) / len(losses) + math.sqrt(math.log(1 / delta) / (2 * len(losses)))


def select_threshold(cases: Sequence[CalibrationCase], alpha: float, grid: Sequence[float], *, method: Literal["hoeffding", "binomial"] = "hoeffding",
                     delta: float = DELTA) -> ThresholdSelection:
    """Descend `grid` from the strictest threshold; return the loosest threshold reached before the first step that is not accepted (None if the first)."""
    steps: list[ThresholdStep] = []
    for tau in sorted(set(grid), reverse=True):
        answered = [c for c in cases if c.confidence >= tau]
        if method == "hoeffding":
            bound = _hoeffding_bound(cases, tau, alpha, delta)
            ok = bound <= 0.0
            n_units, n_wrong = len(answered), sum(c.wrong for c in answered)
        else:
            first: dict[str, CalibrationCase] = {}
            for c in answered:
                first.setdefault(c.article, c)
            n_units, n_wrong = len(first), sum(c.wrong for c in first.values())
            ok = n_units > 0 and fixed_sequence_stop([(n_units, n_wrong)], alpha, 1 - delta) == 1
            bound = n_wrong / n_units if n_units else math.inf
        steps.append(ThresholdStep(tau=tau, n_answered=n_units, n_wrong=n_wrong, bound=round(bound, 6) if math.isfinite(bound) else 1e9, accepted=ok))
        if not ok:
            break
    accepted = [s.tau for s in steps if s.accepted]
    return ThresholdSelection(tau=min(accepted) if accepted else None, method=method, alpha=alpha, delta=delta, steps=steps)
