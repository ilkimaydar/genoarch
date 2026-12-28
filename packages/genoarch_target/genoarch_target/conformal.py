"""Tier 3 set construction: class-conditional (Mondrian) split conformal rule (S09 section 4, "Set construction", and section 5).

Score s = 1 - p(y|x). Per class c, the threshold q_c is a quantile of the calibration scores of genes whose true class is c. A class with fewer than
ceil(1/alpha) - 1 calibration genes (9 at alpha 0.10) gets an infinite threshold and is always included. The set is C(x) = {c : 1 - p(c|x) <= q_c}.

This module holds the arithmetic only. It trains nothing and reads no label set: calibration on real reference data is a later wave (backlog B8, B9).
A threshold that is infinite is written as `None` in JSON (JSON has no infinity).
"""

from __future__ import annotations

import math
from fractions import Fraction
from typing import Mapping, Sequence

from .vocab import CLASSES


def quantile_index(n: int, alpha: float) -> int:
    """Index k = ceil((n + 1)(1 - alpha)) of the order statistic that is the threshold.

    alpha is read as the decimal text it is written with (0.18 is 9/50) and the product is exact, so that no float rounding can lift the rank by one
    (VER16-14: float math gave one rank too high for 1,159 of 198,000 whole-percent alphas with n up to 2,000).
    """
    return math.ceil((n + 1) * (1 - Fraction(str(alpha))))


def qhat(scores: Sequence[float], alpha: float) -> float:
    """Threshold from the calibration scores of ONE true class; infinity when there are too few points."""
    n = len(scores)
    k = quantile_index(n, alpha)
    return math.inf if k > n else sorted(scores)[k - 1]


def min_calibration_n(alpha: float) -> int:
    """Smallest calibration count per class with a finite threshold: ceil(1/alpha) - 1 (9 at alpha 0.10)."""
    if not 0 < alpha < 1:
        raise ValueError("alpha must be strictly between 0 and 1")
    return math.ceil(1 / alpha) - 1


def calibrate(scores_by_class: Mapping[str, Sequence[float]], alpha: float) -> tuple[dict[str, int], dict[str, float]]:
    """(n_cal, q_hat) per class from calibration scores. Classes with no scores get n 0 and an infinite threshold."""
    n_cal = {c: len(scores_by_class.get(c, ())) for c in CLASSES}
    q_hat = {c: qhat(scores_by_class.get(c, ()), alpha) for c in CLASSES}
    return n_cal, q_hat


def prediction_set(p_hat: Mapping[str, float], q: Mapping[str, float]) -> set[str]:
    """Classes kept: 1 - p <= q[class]. A class missing from `q` has an infinite threshold."""
    return {c for c in CLASSES if 1 - p_hat[c] <= q.get(c, math.inf)}


def too_small_classes(n_cal: Mapping[str, int], alpha: float) -> list[str]:
    """Classes whose calibration count is below the minimum (their threshold is infinite and they are always included)."""
    floor = min_calibration_n(alpha)
    return [c for c in CLASSES if n_cal.get(c, 0) < floor]


def coverage_floor(alpha: float, n: int) -> float:
    """S09 section 8, AT2: 1 - alpha - 2 sqrt(alpha (1 - alpha) / n), the lower band for a class with n >= 50 held-out genes."""
    if n <= 0:
        raise ValueError("n must be positive")
    return 1 - alpha - 2 * math.sqrt(alpha * (1 - alpha) / n)
