"""S01-12: marginalise the ranking over uncertain terms (S01 section 4, 1c).

Each text term is included with probability equal to its confidence, the ranker runs on the included terms, and the posteriors of the draws are
averaged. Terms with confidence 1 (typed terms) are always included. `rank_stability` reports how often a draw's top-1 disease is the top-1 of the
average (this package's definition: section 4 names the number without defining it).

Deterministic: the draws come from a seeded `random.Random`; the same seed, terms and ranker give the same average. Draws that include the same
terms are ranked once and counted. A draw that includes no present term is skipped and counted. With no uncertain term the ranker runs once and
`rank_stability` is 1: the result is then the ranker's own, which keeps parity with the unmarginalised engine.
"""
from __future__ import annotations

import math
import random
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any, Optional

from genoarch_dag import derive_seed
from genoarch_phenotyping import RankedDisease, Ranking, ranking_from_analysis

from . import constants as C

RankFn = Callable[[Sequence[str], Sequence[str]], Ranking]


@dataclass(frozen=True)
class Marginalised:
    """The averaged ranking (the whole ranked universe) and the counts behind it."""

    ranking: Ranking
    rank_stability: float
    n_draws_requested: int
    n_draws_used: int
    n_empty_draws: int
    n_uncertain_terms: int
    seed: int


def draw_seed(root_seed: int, case_id: str) -> int:
    """The seed of one case's draws: derived from the root seed, the case id and fixed stage and group names (genoarch_dag.derive_seed)."""
    return derive_seed(root_seed, case_id, C.STAGE_TOKEN, C.SEED_ATTEMPT_GROUP)


def _check_full(ranking: Ranking) -> dict[str, float]:
    if len(ranking.diseases) != ranking.n_universe:
        raise ValueError("a draw must rank the whole disease universe so that the average is exact; ask the ranker for every disease")
    return {d.id: d.posterior for d in ranking.diseases}


def _top1(posteriors: Mapping[str, float]) -> str:
    return min(posteriors, key=lambda disease: (-round(posteriors[disease], 12), disease))


def marginalise(
    present: Sequence[str],
    absent: Sequence[str],
    present_conf: Mapping[str, float],
    absent_conf: Mapping[str, float],
    rank_fn: RankFn,
    *,
    seed: int,
    n_draws: int = C.DEFAULT_DRAWS,
) -> Marginalised:
    """Average the ranker's posteriors over `n_draws` random inclusions of the uncertain terms. `present_conf` and `absent_conf` give the
    probability of including a term (default 1); `rank_fn(present, absent)` must rank the whole universe."""
    if n_draws < 1:
        raise ValueError("n_draws must be at least 1")
    uncertain_present = [t for t in sorted(present) if present_conf.get(t, 1.0) < 1.0]
    uncertain_absent = [t for t in sorted(absent) if absent_conf.get(t, 1.0) < 1.0]
    n_uncertain = len(uncertain_present) + len(uncertain_absent)
    if n_uncertain == 0:
        single = rank_fn(list(present), list(absent))
        _check_full(single)
        return Marginalised(single, 1.0, 0, 1, 0, 0, seed)

    rng = random.Random(seed)
    tally: dict[tuple[tuple[str, ...], tuple[str, ...]], int] = {}
    empty = 0
    for _ in range(n_draws):
        kept_present = tuple(t for t in sorted(present) if present_conf.get(t, 1.0) >= 1.0 or rng.random() < present_conf[t])
        kept_absent = tuple(t for t in sorted(absent) if absent_conf.get(t, 1.0) >= 1.0 or rng.random() < absent_conf[t])
        if not kept_present:
            empty += 1
            continue
        tally[(kept_present, kept_absent)] = tally.get((kept_present, kept_absent), 0) + 1
    if not tally:  # every draw dropped every present term: fall back to the whole profile and say so through the counts
        single = rank_fn(list(present), list(absent))
        _check_full(single)
        return Marginalised(single, 1.0, 0, 1, empty, n_uncertain, seed)

    used = sum(tally.values())
    rankings = {key: rank_fn(list(key[0]), list(key[1])) for key in sorted(tally)}
    by_draw = {key: _check_full(r) for key, r in rankings.items()}
    first = next(iter(rankings.values()))
    genes = {d.id: d.genes for d in first.diseases}
    average = {
        disease: min(1.0, math.fsum(by_draw[key][disease] * count for key, count in tally.items()) / used) for disease in by_draw[next(iter(by_draw))]
    }
    order = sorted(average, key=lambda disease: (-round(average[disease], 12), disease))
    top = order[0]
    stable = sum(count for key, count in tally.items() if _top1(by_draw[key]) == top)
    ranking = Ranking(tuple(RankedDisease(d, average[d], genes[d]) for d in order), first.n_universe)
    return Marginalised(ranking, stable / used, n_draws, used, empty, n_uncertain, seed)


class EngineRanker:
    """The genoarch_core engine as the ranker of 1c: `full` runs the whole analysis once (open-world test, next findings, hypotheses) and `draw`
    ranks one draw with the open-world test off. Both rank every disease of the universe."""

    def __init__(self, engine: Any, *, universe: Optional[str] = None, null_samples: Optional[int] = None, n_next: int = 10) -> None:
        self.engine = engine
        self.universe = universe
        self.null_samples = null_samples
        self.n_next = n_next

    def full(self, present: Sequence[str], absent: Sequence[str]) -> tuple[Ranking, dict[str, Any]]:
        """The ranking of the whole profile and the engine's analysis dict (for the open-world result and the hypotheses)."""
        analysis = self.engine.analyze(
            list(present), list(absent), top_k=self.engine.kb.n_diseases, n_next=self.n_next, universe=self.universe, null_samples=self.null_samples,
            evidence_k=0, parts=("rank", "next", "hypotheses"),
        )
        return ranking_from_analysis(analysis), analysis

    def draw(self, present: Sequence[str], absent: Sequence[str]) -> Ranking:
        """The ranking of one draw: the open-world test is off (`DRAW_NULL_SAMPLES`), so it costs one scoring pass."""
        analysis = self.engine.analyze(
            list(present), list(absent), top_k=self.engine.kb.n_diseases, universe=self.universe, null_samples=C.DRAW_NULL_SAMPLES, evidence_k=0,
            parts=("rank",),
        )
        return ranking_from_analysis(analysis)


def with_full_extras(averaged: Ranking, full: Ranking) -> Ranking:
    """The averaged ranking with the next findings and the open-world verdict of the whole-profile run (the gate reads both from the ranking)."""
    return replace(averaged, next_phenotypes=full.next_phenotypes, open_world_abstain=full.open_world_abstain)
