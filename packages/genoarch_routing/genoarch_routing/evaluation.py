"""Look-correlation evaluation (S08 sections 5 and 8; backlog task 13, the synthetic part only).

How often does a case with no signal alert at least once over repeated looks? With independent looks the chance is `1 - (1 - alpha)^looks`; when each
release changes the evidence only a little the looks are correlated and the chance is lower. This module simulates a synthetic AR(1) null score (the
design of `S08_examples/s08_synthetic_checks.py`, PART 2) with numpy and a seed, so the Bonferroni look budget of `watch.per_look_alpha` can be checked
against the spec's recorded figures. It is a toy null, not replay data: the permuted-null replay on real releases (task 12) is not built here.
"""

from __future__ import annotations

import math
from typing import Any, Dict

import numpy as np

from .common import RoutingError

SPEC_SEED = 20261223  # the seed printed in the spec's synthetic check


def normal_isf(alpha: float) -> float:
    """The z value with upper-tail probability `alpha` for a standard normal, by bisection on `0.5 * erfc(z / sqrt(2))` (standard library only)."""
    if not (0.0 < alpha < 1.0):
        raise RoutingError("alpha must lie between 0 and 1")
    low, high = -40.0, 40.0
    for _ in range(200):
        mid = 0.5 * (low + high)
        if 0.5 * math.erfc(mid / math.sqrt(2.0)) > alpha:
            low = mid
        else:
            high = mid
    return 0.5 * (low + high)


def ar1_false_alert_rate(alpha_per_look: float, rho: float, *, looks: int = 36, n_paths: int = 20000, seed: int = SPEC_SEED) -> Dict[str, Any]:
    """The share of no-signal paths that cross the per-look threshold at least once in `looks` looks.

    The score is a stationary AR(1) series with unit variance and lag-one correlation `rho`; a look alerts when the score is above the z value whose upper
    tail is `alpha_per_look`. Returns the counts, the rate and its binomial standard error. Deterministic for a given seed and numpy version.
    """
    if not (0.0 <= rho < 1.0):
        raise RoutingError("rho must lie in [0, 1)")
    if looks < 1 or n_paths < 1:
        raise RoutingError("looks and n_paths must be at least 1")
    threshold = normal_isf(alpha_per_look)
    rng = np.random.default_rng(seed)
    score = rng.standard_normal(n_paths)
    alerted = score > threshold
    scale = math.sqrt(1.0 - rho * rho)
    for _ in range(1, looks):
        score = rho * score + scale * rng.standard_normal(n_paths)
        alerted |= score > threshold
    count = int(alerted.sum())
    rate = count / n_paths
    return {
        "alpha_per_look": alpha_per_look,
        "rho": rho,
        "looks": looks,
        "n_paths": n_paths,
        "seed": seed,
        "threshold_z": round(threshold, 6),
        "alerting_paths": count,
        "rate": rate,
        "standard_error": math.sqrt(rate * (1.0 - rate) / n_paths),
    }
