"""Look-correlation evaluation (S08 sections 5 and 8; backlog task 13, the synthetic part only).

How often does a case with no signal alert at least once over repeated looks? With independent looks the chance is `1 - (1 - alpha)^looks`; when each
release changes the evidence only a little the looks are correlated and the chance is lower. This module simulates a synthetic AR(1) null score (the
design of `S08_examples/s08_synthetic_checks.py`, PART 2) with numpy and a seed, so the Bonferroni look budget of `watch.per_look_alpha` can be checked
against the spec's recorded figures. It is a toy null, not replay data: the permuted-null replay on real releases (task 12) is not built here.

The metric arithmetic of S08 section 8 that does not need replay data is here too: the alert burden per 1,000 case-cycles, the share of permuted-label null
cases that alert at least once in 36 looks (set beside the 5% target of section 8 (e), a target and not a measurement), and the seeded label permutation
that makes such null cases. They take the alert records of a run as input; the run itself (replay of dated releases) is not built.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Mapping, Sequence

import numpy as np

from .common import RoutingError

SPEC_SEED = 20261223  # the seed printed in the spec's synthetic check
BURDEN_PER = 1000  # S08 section 8: alert burden is counted per 1,000 case-cycles (a case-cycle is one case at one monthly look)
NULL_ALERT_TARGET = 0.05  # S08 section 8 (e): at most 5% of permuted-null cases alert in any of 36 looks; a target of the specification, not measured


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


def _count(value: Any, name: str, minimum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise RoutingError(name + " must be a whole number of at least " + str(minimum))
    return value


def alert_burden(alerts: int, case_cycles: int) -> Dict[str, Any]:
    """Alerts per 1,000 case-cycles (S08 section 8). Reported, never a gate. A case-cycle is one case at one monthly look: at most one alert each."""
    count = _count(alerts, "alerts", 0)
    cycles = _count(case_cycles, "case_cycles", 1)
    if count > cycles:
        raise RoutingError("alerts cannot outnumber case-cycles")
    return {"alerts": count, "case_cycles": cycles, "per": BURDEN_PER, "burden": BURDEN_PER * count / cycles}


def permuted_null_report(alerts_by_case: Mapping[str, Sequence[bool]], *, looks: int = 36) -> Dict[str, Any]:
    """The share of permuted-label null cases that alert at least once in their first `looks` looks, beside the 5% target of S08 section 8 (e).

    `alerts_by_case` maps each null case to its alert flags, one per look in order. The target is a target of the specification, not a measurement, and a
    result within it says nothing about real cases; the permuted replay that produces the flags (task 12) is not built here.
    """
    run_looks = _count(looks, "looks", 1)
    if not alerts_by_case:
        raise RoutingError("at least one null case is needed")
    alerting = 0
    for flags in alerts_by_case.values():
        if len(flags) < run_looks:
            raise RoutingError("a null case has fewer alert flags than the run has looks")
        alerting += 1 if any(bool(flag) for flag in list(flags)[:run_looks]) else 0
    rate = alerting / len(alerts_by_case)
    return {
        "cases": len(alerts_by_case),
        "looks": run_looks,
        "alerting_cases": alerting,
        "rate": rate,
        "target": NULL_ALERT_TARGET,
        "within_target": rate <= NULL_ALERT_TARGET,
        "note": "a target of the specification, not a measurement",
    }


def permute_labels(labels: Sequence[str], seed: int = SPEC_SEED) -> List[str]:
    """The labels in a seeded random order: pairing them with the cases breaks any link between evidence and outcome, which makes a permuted-label null case."""
    order = np.random.default_rng(seed).permutation(len(labels))
    return [labels[int(i)] for i in order]
