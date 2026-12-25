"""Points, odds and posteriors: the arithmetic of S04 section 4.5 (Tavtigian 2018 and 2020 as the specification states them).

Strength labels count 1, 2, 4 and 8 points. A point total maps to odds of pathogenicity `prior / (1 - prior) * c ** (points / 8)` and to a
posterior. Tier bands over points: P at 10 or more, LP 6 to 9, VUS 0 to 5, LB -1 to -6, B -7 or fewer. The exact posterior at 6 points is
0.8999 at the default prior and odds, just under 0.90, so a posterior-based tier differs from the published band at that one total; both are provided.
Nothing here is a clinical statement: a tier code labels a range of points.
"""

from __future__ import annotations

import math
from typing import Optional

DEFAULT_PRIOR = 0.10
DEFAULT_C = 350.0
STRENGTH_POINTS = {"supporting": 1, "moderate": 2, "strong": 4, "very_strong": 8}
TIERS = ("P", "LP", "VUS", "LB", "B")
LP_FLOOR = 6
LB_CEILING = -1

# The five (prior, odds) settings listed beside the example of S04 (S04_examples/example_output.json and points_to_posterior.csv).
PRIOR_SENSITIVITY_SETTINGS = ((0.10, 350.0), (0.0441, 1124.0), (0.0441, 350.0), (0.20, 350.0), (0.30, 350.0))

# Precision targets of S04 section 5 (it reads the posterior bands as precision): P 0.99, P or LP 0.90, B or LB 0.90, B 0.99.
TARGETS = {"P": 0.99, "LP_or_P": 0.90, "LB_or_B": 0.90, "B": 0.99}


def likelihood_ratio(points: float, c: float = DEFAULT_C) -> float:
    """Likelihood ratio of a point total: `c ** (points / 8)`."""
    return c ** (points / 8.0)


def posterior(points: float, prior: float = DEFAULT_PRIOR, c: float = DEFAULT_C) -> float:
    """Posterior probability of the pathogenic direction for a point total (a model value, not an empirical frequency)."""
    if not 0.0 < prior < 1.0 or c <= 1.0:
        raise ValueError("prior must be inside (0, 1) and c above 1")
    try:
        odds = prior / (1.0 - prior) * likelihood_ratio(points, c)
    except OverflowError:  # an extreme `c` with positive points: the posterior is 1 to float precision
        return 1.0
    if math.isinf(odds):
        return 1.0
    return odds / (1.0 + odds)


def tier_from_points(total: int) -> str:
    """The published points bands of S04 section 4.5."""
    if total >= 10:
        return "P"
    if total >= LP_FLOOR:
        return "LP"
    if total >= 0:
        return "VUS"
    if total >= -6:
        return "LB"
    return "B"


def tier_from_posterior(p: float, tol: float = 1e-9) -> str:
    """Posterior bands as the reference file states them (P above 0.99, LP from 0.90, VUS from 0.10, LB from 0.001, else B)."""
    if p > 0.99 + tol:
        return "P"
    if p >= 0.90 - tol:
        return "LP"
    if p >= 0.10 - tol:
        return "VUS"
    if p >= 0.001 - tol:
        return "LB"
    return "B"


def points_to_reach(total: int, tier: str) -> int:
    """Signed extra points that move a total into `tier` (positive towards P and LP, negative towards LB and B); 0 when already there or beyond."""
    need = {"P": 10 - total, "LP": LP_FLOOR - total, "LB": LB_CEILING - total, "B": -7 - total}[tier]
    return max(0, need) if tier in ("P", "LP") else min(0, need)


def prior_sensitivity(total: int, settings: tuple = PRIOR_SENSITIVITY_SETTINGS) -> list[dict]:
    """The posterior and the posterior-band tier of one total under each (prior, odds) setting, rounded to 4 decimals."""
    return [
        {"prior": prior, "c": c, "p": round(posterior(total, prior, c), 4), "tier": tier_from_posterior(posterior(total, prior, c))} for prior, c in settings
    ]


def round_p(value: Optional[float]) -> Optional[float]:
    """Rounding rule of every probability in the output: 4 decimals (round-half-even on the binary value, as Python does)."""
    return None if value is None else round(value, 4)
