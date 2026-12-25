"""Evaluation harness skeleton for 5c on synthetic cases (SX3-05 and SX3-06, offline part only).

Spec sections 4.3, 4.4, 5 and 8: every query is masked for its own publication (leave-own-publication-out); the floor per size stratum is the 95th
percentile of the best score among calibration queries whose gene and disease have no case from another publication, calibrated on half the
publications and checked on the other half; the report gives the false-listing rate, the list rate and the recall at 10 among answerable listed
queries, with a bootstrap over publications. Acceptance (spec section 8, "my picks"): false listing at most 0.10 on the held-out half, recall at
10 among answerable listed lists at least 0.70, ten times random at rank 10, coverage reported.

Not built: the measurement on the real Phenopacket Store (a download and the case-data terms are needed, SX3-09) and the SL10 8.2 strata other than
term count. Nothing here was calibrated on real data, and the numbers printed for a synthetic corpus say nothing about real performance. The
percentile rule (nearest rank) and the split (a seeded shuffle of the sorted publication ids) are this package's picks (UNVERIFIED; the spec names the
95th percentile but not the rule).
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Callable, Optional, Sequence

from .corpus import CorpusIndex
from .ontology import IcTable
from .similarity import score, stratum_of
from .vocab import MIN_TERMS, STRATA

KS = (1, 3, 10, 20)  # the ranks of spec section 5
FALSE_LISTING_MAX = 0.10  # spec section 8 (my pick)
RECALL_AT_10_MIN = 0.70  # spec section 8 (my pick)
RANDOM_MULTIPLE_MIN = 10.0  # spec section 8 (my pick)
FLOOR_QUANTILE = 0.95  # spec section 4.4


@dataclass(frozen=True)
class QueryEval:
    """One leave-own-publication-out query: its publication, stratum, whether it is answerable and the outcome of the ranking."""

    case_id: str
    pub: str
    stratum: str
    answerable: bool  # another publication has a case with the same gene
    no_match: bool  # no other publication has a case with the same gene or the same disease
    best_score: float
    gene_hit_at: dict[int, bool]  # does the top k contain a case that shares a gene


def evaluate_queries(corpus: CorpusIndex, ontology: IcTable) -> list[QueryEval]:
    """Run every case with at least four terms as a query with its own publication masked; no floor is applied here."""
    results: list[QueryEval] = []
    for query in corpus.cases:
        if len(query.terms) < MIN_TERMS:
            continue
        others = [case for case in corpus.cases if case.pub != query.pub]
        ranked = sorted(((score(ontology, sorted(query.terms), sorted(case.terms)), case) for case in others), key=lambda pair: (-pair[0], pair[1].case_id))
        genes = set(query.genes)
        answerable = any(genes & set(case.genes) for case in others)
        no_match = not answerable and not any(case.disease.id == query.disease.id for case in others)
        hits = {k: any(genes & set(case.genes) for _, case in ranked[:k]) for k in KS}
        results.append(QueryEval(query.case_id, query.pub, stratum_of(len(query.terms)), answerable, no_match, ranked[0][0] if ranked else 0.0, hits))
    return results


def split_publications(publications: Sequence[str], seed: int) -> tuple[list[str], list[str]]:
    """Two halves of the publication ids: a seeded shuffle of the sorted ids, the first half for calibration, the rest held out."""
    ordered = sorted(set(publications))
    random.Random(seed).shuffle(ordered)
    half = len(ordered) // 2
    return sorted(ordered[:half]), sorted(ordered[half:])


def nearest_rank_quantile(values: Sequence[float], q: float) -> float:
    """The smallest value that has at least a fraction `q` of the values at or below it (the nearest-rank rule). Raises on an empty list."""
    if not values:
        raise ValueError("no values")
    ordered = sorted(values)
    return ordered[max(0, math.ceil(q * len(ordered)) - 1)]


def calibrate_floors(evals: Sequence[QueryEval], publications: Sequence[str], *, q: float = FLOOR_QUANTILE) -> dict[str, Optional[float]]:
    """The floor of each stratum from the no-match queries of the calibration publications; None where a stratum has no such query."""
    chosen = set(publications)
    floors: dict[str, Optional[float]] = {}
    for stratum in STRATA:
        values = [item.best_score for item in evals if item.pub in chosen and item.no_match and item.stratum == stratum]
        floors[stratum] = nearest_rank_quantile(values, q) if values else None
    return floors


def held_out_report(evals: Sequence[QueryEval], publications: Sequence[str], floors: dict[str, Optional[float]]) -> dict[str, object]:
    """Counts and rates on the held-out publications: no-match queries that got a list, lists over all queries, recall at 10 among listed answerable."""
    chosen = set(publications)
    held = [item for item in evals if item.pub in chosen and floors.get(item.stratum) is not None]
    listed = [item for item in held if item.best_score >= floors[item.stratum]]  # type: ignore[operator]
    no_match = [item for item in held if item.no_match]
    answerable_listed = [item for item in listed if item.answerable]
    return {
        "n_queries": len(held),
        "n_listed": len(listed),
        "n_no_match": len(no_match),
        "n_answerable_listed": len(answerable_listed),
        "false_listing": _rate(sum(1 for item in no_match if item in listed), len(no_match)),
        "list_rate": _rate(len(listed), len(held)),
        "recall_at_10_listed": _rate(sum(1 for item in answerable_listed if item.gene_hit_at[10]), len(answerable_listed)),
    }


def _rate(numerator: int, denominator: int) -> Optional[float]:
    return numerator / denominator if denominator else None


def cluster_bootstrap_interval(values_by_cluster: dict[str, list[float]], *, draws: int, seed: int, level: float = 0.95) -> tuple[float, float]:
    """Percentile interval of the mean of per-query values, resampling whole clusters (publications) with replacement (spec: cluster bootstrap)."""
    clusters = sorted(values_by_cluster)
    if not clusters:
        raise ValueError("no clusters")
    rng = random.Random(seed)
    means = []
    for _ in range(draws):
        sample = [value for name in (rng.choice(clusters) for _ in clusters) for value in values_by_cluster[name]]
        means.append(sum(sample) / len(sample) if sample else 0.0)
    low = nearest_rank_quantile(means, (1 - level) / 2)
    high = nearest_rank_quantile(means, 1 - (1 - level) / 2)
    return low, high


def acceptance(report: dict[str, object], *, random_recall_at_10: Optional[float] = None) -> dict[str, object]:
    """Judge a held-out report against the spec section 8 picks. A missing figure is not a pass: it is reported as `not_measured`."""

    def verdict(value: Optional[float], test: Callable[[float], bool]) -> str:
        return "not_measured" if value is None else ("pass" if test(value) else "fail")

    false_listing = report.get("false_listing")
    recall = report.get("recall_at_10_listed")
    multiple = None if (recall is None or not random_recall_at_10) else float(recall) / random_recall_at_10  # type: ignore[arg-type]
    return {
        "false_listing": verdict(false_listing, lambda v: v <= FALSE_LISTING_MAX),  # type: ignore[arg-type]
        "recall_at_10": verdict(recall, lambda v: v >= RECALL_AT_10_MIN),  # type: ignore[arg-type]
        "times_random_at_10": verdict(multiple, lambda v: v >= RANDOM_MULTIPLE_MIN),
    }
