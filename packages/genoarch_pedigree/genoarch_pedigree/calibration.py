"""Exact null calibration of the Bayes factor by enumeration (S16 section 5 and task S16-11).

Nothing is calibrated empirically in v0 (no public family set has labelled segregation evidence, section 8). What can be verified is a model-based property:
under the neutral model the expected Bayes factor is 1, so P(BF >= c) <= 1/c (Markov). `exact_distribution` lists every genotype pattern of the tested
relatives with its Bayes factor, its probability under the neutral law (p0) and under the alternative law with the true penetrances (p1);
`calibration_summary` reads E_null[BF] and the tail table from it. The bound ignores the true penetrance, so it survives misspecification but power does
not (section 5). Research use only.
"""
from __future__ import annotations

import itertools
from collections.abc import Mapping, Sequence
from typing import Any, Optional

from .engine import LikelihoodEngine, Model
from .model import S16InputError

DEFAULT_THRESHOLDS = (2.0797, 4.3253, 8.0, 18.7083, 32.0, 350.0)  # the c values of the spec's calibration table (calibration_exact.csv)


def exact_distribution(engine: LikelihoodEngine, proband: str, tested: Sequence[str], *, truth: Optional[Model] = None,
                       states: Sequence[str] = ("ref", "het", "hom"), proband_call: str = "het") -> list[tuple[tuple[str, ...], float, float, float]]:
    """Rows (pattern, bf, p1, p0) over every pattern of `tested` (the proband keeps `proband_call`). `engine` carries the assumed model; `truth`
    (another model, same pedigree) gives the alternative law. Patterns with zero neutral probability are left out."""
    truth_engine = LikelihoodEngine(engine.pedigree, truth) if truth is not None else engine
    only = {proband: proband_call}
    b_truth, b_assumed = truth_engine.likelihood(only), engine.likelihood(only)
    n_p = engine.likelihood(only, phenotypes=False)
    if b_truth <= 0 or b_assumed <= 0 or n_p <= 0:  # the proband's own phenotype and call cannot happen together under the model: no factor is defined
        raise S16InputError("E_PROBAND_IMPOSSIBLE", "proband")
    rows = []
    for pattern in itertools.product(states, repeat=len(tested)):
        g: dict[str, str] = dict(zip(tested, pattern))
        g[proband] = proband_call
        p0 = engine.likelihood(g, phenotypes=False) / n_p
        if p0 <= 0:
            continue
        p1 = truth_engine.likelihood(g) / b_truth
        bf = (engine.likelihood(g) / b_assumed) / p0
        rows.append((pattern, bf, p1, p0))
    return rows


def calibration_summary(rows: Sequence[tuple[tuple[str, ...], float, float, float]], thresholds: Sequence[float] = DEFAULT_THRESHOLDS) -> dict[str, Any]:
    """E_null[BF], the two probability sums (both 1 when the enumeration is complete), the extremes, and for each c the tail P_null(BF >= c), the
    Markov bound 1/c and the tail under the alternative."""
    bfs = [bf for _, bf, _, _ in rows]
    return {
        "E_null_bf": sum(p0 * bf for _, bf, _, p0 in rows), "sum_p0": sum(r[3] for r in rows), "sum_p1": sum(r[2] for r in rows),
        "bf_max": max(bfs), "bf_min": min(bfs), "n_patterns": len(rows),
        "table": [{"c": c, "P_null_bf_ge_c": sum(p0 for _, bf, _, p0 in rows if bf >= c), "markov_bound_1_over_c": 1.0 / c,
                   "P_alt_bf_ge_c": sum(p1 for _, bf, p1, _ in rows if bf >= c)} for c in thresholds],
    }


def markov_holds(summary: Mapping[str, Any], tolerance: float = 1e-12) -> bool:
    """True when no row of the tail table exceeds the Markov bound."""
    return all(row["P_null_bf_ge_c"] <= row["markov_bound_1_over_c"] + tolerance for row in summary["table"])


__all__ = ["DEFAULT_THRESHOLDS", "calibration_summary", "exact_distribution", "markov_holds"]
