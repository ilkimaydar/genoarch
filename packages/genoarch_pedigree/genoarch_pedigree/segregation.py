"""Segregation Bayes factor, sensitivity grid, attainable evidence and next-best tests (S16 sections 4.2, 4.4 and 4.6; tasks S16-05, S16-07 and S16-09).

The Bayes factor is P1(genotypes of the other typed relatives | proband genotype, phenotypes) over P0(same | proband genotype): the same family's genotypes if
the candidate is the disease allele (P1, with penetrances) against a neutral marker (P0, no penetrance), conditioned on the proband to limit ascertainment
bias (section 4.2). The reported value is the worst case over a 36-setting grid (section 4.4); settings are the spec's for a dominant model, and the
recessive and X-linked grids are this package's analogue (UNVERIFIED: the spec asks for them in S16-07 but does not give the ranges). Attainable evidence is
exact enumeration of genotype patterns of the typed relatives up to `MAX_EXACT_PATTERNS`, then a seeded Monte Carlo estimate. Research use only.
"""
from __future__ import annotations

import itertools
import math
import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any, Optional

from .engine import LikelihoodEngine, Model
from .model import Pedigree
from .rules import SUPPORTING_ODDS

F1_GRID = (0.5, 0.7, 0.9, 0.99)  # S16 section 4.4 (ranges "my pick, not fitted")
F0_GRID = (0.001, 0.01, 0.05)
Q_GRID = (1e-5, 1e-4, 1e-3)
MAX_EXACT_PATTERNS = 1024  # package pick (the reference enumerates up to 8 typed relatives); beyond this a seeded Monte Carlo estimate is reported
MC_SAMPLES = 400  # package pick
DEFAULT_SEED = 16  # the step number; any seed gives a reproducible estimate


@dataclass(frozen=True)
class BayesFactor:
    """The four likelihoods and the Bayes factor; `status` is "OK" or "IMPOSSIBLE_UNDER_MODEL" (then `bf` is None)."""

    bf: Optional[float]
    log10_bf: Optional[float]
    status: str
    a: float
    b: float
    n: float
    n_proband: float


def bayes_factor(engine: LikelihoodEngine, genotypes: Mapping[str, str], proband: str, *, status: Optional[Mapping[str, str]] = None) -> BayesFactor:
    """Full-likelihood Bayes factor conditioned on the proband genotype (needs the proband typed)."""
    if genotypes.get(proband) is None:
        raise ValueError("proband genotype required")
    only = {proband: genotypes[proband]}
    a, b = engine.likelihood(genotypes, status=status), engine.likelihood(only, status=status)
    n, n_p = engine.likelihood(genotypes, phenotypes=False), engine.likelihood(only, phenotypes=False)
    if n <= 0 or b <= 0 or n_p <= 0:
        return BayesFactor(None, None, "IMPOSSIBLE_UNDER_MODEL", a, b, n, n_p)
    bf = (a / b) / (n / n_p)
    return BayesFactor(bf, math.log10(bf) if bf > 0 else None, "OK", a, b, n, n_p)


def grid_models(base: Model) -> list[tuple[tuple[float, float, float], Model]]:
    """The 36 grid settings as (setting, model) pairs, setting = (f1, f0, q). Dominant: penetrance (f0, f1, f1) for every class. Recessive (package analogue):
    (f0, f0, f1), so carriers keep the background rate. X-linked (package analogue): males (f0, f1, f1), females (f0, base heterozygous value, f1)."""
    out = []
    for f1, f0, q in itertools.product(F1_GRID, F0_GRID, Q_GRID):
        if base.mode == "AD":
            pen: dict[str, Any] = {k: (f0, f1, f1) for k in base.pen}
        elif base.mode == "AR":
            pen = {k: (f0, f0, f1) for k in base.pen}
        else:
            pen = {k: {"M": (f0, f1, f1), "F": (f0, (v["F"][1] if isinstance(v, Mapping) and "F" in v else 0.05), f1)} for k, v in base.pen.items()}
        out.append(((f1, f0, q), replace(base, q=q, pen=pen)))
    return out


def sensitivity(pedigree: Pedigree, base: Model, genotypes: Mapping[str, str], proband: str) -> Optional[dict[str, Any]]:
    """Bayes factor over the 36-setting grid: `{"n", "bf_min", "bf_max", "grid"}`, or None when no setting gives a usable factor."""
    values = []
    for setting, model in grid_models(base):
        result = bayes_factor(LikelihoodEngine(pedigree, model), genotypes, proband)
        if result.bf is not None:
            values.append((setting, result.bf))
    if not values:
        return None
    bfs = [v for _, v in values]
    return {"n": len(values), "bf_min": min(bfs), "bf_max": max(bfs), "grid": values}


@dataclass(frozen=True)
class Attainable:
    """The largest and smallest Bayes factor any genotype pattern of the tested relatives could give. `method` is "exact" or "monte_carlo" (an estimate
    inside the true range), `n_patterns` how many were evaluated."""

    bf_max: Optional[float]
    bf_min: Optional[float]
    method: str
    n_patterns: int


def _pattern_states(mode: str) -> tuple[str, ...]:
    return ("ref", "het") if mode == "AD" else ("ref", "het", "hom")


def attainable_evidence(engine: LikelihoodEngine, genotypes: Mapping[str, str], proband: str, tested: Sequence[str], *,
                        max_exact_patterns: int = MAX_EXACT_PATTERNS, samples: int = MC_SAMPLES, seed: int = DEFAULT_SEED) -> Attainable:
    """Range of the Bayes factor over genotype patterns of `tested` (the proband keeps its own call). Exact when the patterns fit `max_exact_patterns`."""
    states = _pattern_states(engine.model.mode)
    only = {proband: genotypes[proband]}
    b = engine.likelihood(only)
    n_p = engine.likelihood(only, phenotypes=False)

    def bf_of(pattern: Sequence[str]) -> Optional[float]:
        g = dict(zip(tested, pattern))
        g[proband] = genotypes[proband]
        p0 = engine.likelihood(g, phenotypes=False) / n_p if n_p > 0 else 0.0
        if p0 <= 0 or b <= 0:
            return None
        return (engine.likelihood(g) / b) / p0

    if len(states) ** len(tested) <= max_exact_patterns:
        patterns: Sequence[Sequence[str]] = list(itertools.product(states, repeat=len(tested)))
        method = "exact"
    else:
        rng = random.Random(seed)
        by = engine.pedigree.by_id()
        fit = tuple("het" if by[t].status == "A" else "ref" for t in tested)  # the idealised fit: affected carry, everyone else does not
        patterns = [fit, tuple("ref" for _ in tested), tuple("het" for _ in tested)] + [tuple(rng.choice(states) for _ in tested) for _ in range(samples)]
        method = "monte_carlo"
    values = [v for v in (bf_of(p) for p in patterns) if v is not None]
    if not values:
        return Attainable(None, None, method, 0)
    return Attainable(max(values), min(values), method, len(values))


def rank_tests(engine: LikelihoodEngine, genotypes: Mapping[str, str], proband: str, candidates: Optional[Sequence[str]] = None) -> list[dict[str, Any]]:
    """Expected change in log10 Bayes factor, if the candidate is the disease allele, from genotyping one more person, and from first ascertaining the
    phenotype when it is unknown (S16 section 4.6; choosing relatives by expected information gain is published, [BU22]). The gain is a model
    expectation, not a measured benefit. Sorted by gain, ties keep input order."""
    base = bayes_factor(engine, genotypes, proband)
    if base.bf is None:
        return []
    baseline = math.log10(max(base.bf, 1e-12))
    persons = engine.pedigree.persons
    chosen = list(candidates) if candidates is not None else [p.id for p in persons if genotypes.get(p.id) is None]
    status_of = {p.id: p.status for p in persons}
    ranked = []
    for pid in chosen:
        unknown = status_of[pid] == "?"
        expected, reach = 0.0, 0.0
        for status in (("A", "N") if unknown else (status_of[pid],)):
            for state in ("ref", "het", "hom"):
                g = dict(genotypes)
                g[pid] = state
                weight = engine.likelihood(g, status={pid: status}) / base.a if base.a > 0 else 0.0
                if weight <= 0:
                    continue
                result = bayes_factor(engine, g, proband, status={pid: status})
                if result.bf is None:
                    continue
                expected += weight * math.log10(max(result.bf, 1e-12))
                reach += weight if result.bf >= SUPPORTING_ODDS else 0.0
        ranked.append({"id": pid, "needs": "phenotype_and_genotype" if unknown else "genotype", "expected_log10_bf_gain": expected - baseline,
                       "p_reach_supporting": reach})
    return sorted(ranked, key=lambda row: -row["expected_log10_bf_gain"])


__all__ = [
    "DEFAULT_SEED", "F0_GRID", "F1_GRID", "MAX_EXACT_PATTERNS", "MC_SAMPLES", "Q_GRID", "Attainable", "BayesFactor", "attainable_evidence", "bayes_factor",
    "grid_models", "rank_tests", "sensitivity",
]
