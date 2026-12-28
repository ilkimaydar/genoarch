"""1d: the specificity gate. Proceed or abstain, with the numbers and the words behind the verdict (S01 sections 2, 4 and 5).

Rule A (primary): proceed iff the conformal set has at most `k_max` diseases and neither 1a nor 1b abstained. An empty set is not a
proceed (`SET_EMPTY`): there is no candidate to carry forward.
Rule B (challenger): proceed iff the calibrated score is at least `tau`.
`alpha`, `k_max` and `tau` are inputs, never defaults invented here: `alpha` comes with the case (the L1 cascade), `k_max` defaults to the
worked example's value (`constants.DEFAULT_K_MAX`, an open constant), and `tau` and the calibration come from a calibration run (ENG-166). With
no calibration this gate abstains with `GATE_NOT_CALIBRATED` and says so; it never proceeds on arithmetic it cannot back.

A proceed verdict never claims that the true disease is in the index: diseases that are not in it cannot be excluded.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Optional

from . import constants as C
from .conformal import GateCalibration, conformal_set, q_hat, stratum_label
from .lexicon import ic6_of
from .models import ConformalSet, NextEvidence, S1aResult, S1bResult, S1dResult, SelectionRecord


@dataclass(frozen=True)
class RankedDisease:
    """One disease of the ranking: id, posterior, and its genes."""

    id: str
    posterior: float
    genes: tuple[str, ...] = ()


@dataclass(frozen=True)
class NextPhenotype:
    """A finding that would narrow the ranking most: HPO id, label, and the information gain the ranker reports."""

    id: str
    label: str
    gain: float


@dataclass(frozen=True)
class Ranking:
    """What the gate needs from 1c: diseases by posterior (highest first), the size of the ranked universe, next findings, open-world verdict.

    The list must reach past the conformal threshold (or cover the whole universe), so that the set size is exact; ask the engine for
    enough diseases (`top_k`)."""

    diseases: tuple[RankedDisease, ...]
    n_universe: int
    next_phenotypes: tuple[NextPhenotype, ...] = ()
    open_world_abstain: bool = False
    extra: dict[str, Any] = field(default_factory=dict)


def ranking_from_analysis(analysis: Mapping[str, Any]) -> Ranking:
    """A `Ranking` from the dict `genoarch_core.engine.Engine.analyze` returns (its `diseases`, `settings`, `next_phenotypes`, `uncertainty`)."""
    diseases = tuple(RankedDisease(d["id"], float(d["posterior"]), tuple(d.get("genes", ()))) for d in analysis["diseases"])
    nxt = tuple(NextPhenotype(n["id"], n["name"], float(n["eig_bits"])) for n in analysis.get("next_phenotypes", ()))
    world = analysis.get("uncertainty", {}).get("open_world") or {}
    return Ranking(diseases, int(analysis["settings"]["n_universe"]), nxt, bool(world.get("abstain", False)))


def ic_mass_ic6(kb: Any, present_ids: Sequence[str]) -> int:
    """IC mass of a profile: the sum of the information content of the retained present terms, in millionths. (The definition of "IC mass" is
    this package's reading of S01 section 4; the calibration run must use the same one.)"""
    return sum(ic6_of(kb.ic[kb.term_index[i]]) for i in present_ids)


class Gate:
    """1d for one configuration. Holds no state between calls."""

    def __init__(self, calibration: Optional[GateCalibration] = None, *, k_max: Optional[int] = None, tau: Optional[float] = None, rule: str = "A") -> None:
        if rule not in ("A", "B"):
            raise ValueError("rule is 'A' (conformal set size) or 'B' (calibrated score)")
        self.calibration = calibration
        self.k_max = k_max if k_max is not None else (calibration.k_max if calibration and calibration.k_max else C.DEFAULT_K_MAX)
        self.tau = tau if tau is not None else (calibration.tau if calibration else None)
        self.rule = rule

    # ------------------------------------------------------------------------------------------------------------------------------ parts
    @staticmethod
    def _next(ranking: Optional[Ranking]) -> list[NextEvidence]:
        if ranking is None:
            return []
        return [NextEvidence(type="phenotype", id=n.id, gain=max(0.0, n.gain)) for n in ranking.next_phenotypes[: C.NEXT_EVIDENCE_MAX]]

    @staticmethod
    def _tail(ranking: Optional[Ranking]) -> str:
        labels = [n.label for n in (ranking.next_phenotypes if ranking else ())][: C.NEXT_EVIDENCE_MAX]
        return C.MSG_1D_NEXT[len(labels)].format(**{f"next_{i + 1}": label for i, label in enumerate(labels)})

    def _upstream(self, s1a: Optional[S1aResult], s1b: S1bResult) -> Optional[S1dResult]:
        for block, kind in ((s1a, "text"), (s1b, "none")):
            abstain = block.abstain if block is not None else None
            if abstain is not None:
                evidence = [NextEvidence(type="text")] if kind == "text" else []
                return S1dResult(
                    verdict="abstain", score=None, threshold=None, reason_code=C.REASON_UPSTREAM, message=abstain.message, conformal_set=None,
                    next_evidence=evidence, selection_record=None,
                )
        return None

    # ------------------------------------------------------------------------------------------------------------------------------ verdict
    def decide(
        self, s1b: S1bResult, *, s1a: Optional[S1aResult], ranking: Optional[Ranking], alpha: float, ic_mass: int = 0, score: Optional[float] = None,
    ) -> S1dResult:
        """The s1d block. `s1a` is None when no text was given (the "terms" regime). `ic_mass` is `ic_mass_ic6(...)` of `s1b.present`."""
        if not 0.0 < alpha < 1.0:
            raise ValueError("alpha must be between 0 and 1")
        stopped = self._upstream(s1a, s1b)
        if stopped is not None:
            return stopped
        if ranking is None:
            raise ValueError("a ranking is required when neither 1a nor 1b abstained")
        if self.rule == "B":
            return self._rule_b(ranking, score)
        return self._rule_a(s1b, s1a, ranking, alpha, ic_mass, score)

    def _not_calibrated(self, ranking: Ranking, score: Optional[float]) -> S1dResult:
        return S1dResult(
            verdict="abstain", score=score, threshold=self.tau, reason_code=C.REASON_NOT_CALIBRATED, message=C.MSG_NOT_CALIBRATED,
            conformal_set=None, next_evidence=self._next(ranking), selection_record=None,
        )

    def _rule_b(self, ranking: Ranking, score: Optional[float]) -> S1dResult:
        if score is None or self.tau is None:
            return self._not_calibrated(ranking, score)
        if score >= self.tau:
            return S1dResult(
                verdict="proceed", score=score, threshold=self.tau, reason_code=C.REASON_PROCEED_B, message=self._open_world(ranking),
                conformal_set=None, next_evidence=self._next(ranking), selection_record=None,
            )
        return S1dResult(
            verdict="abstain", score=score, threshold=self.tau, reason_code=C.REASON_ABSTAIN_B, message=C.MSG_1D_HEAD_NO_N + self._tail(ranking),
            conformal_set=None, next_evidence=self._next(ranking), selection_record=None,
        )

    @staticmethod
    def _open_world(ranking: Ranking) -> str:
        return C.MSG_OPEN_WORLD if ranking.open_world_abstain else ""

    def _rule_a(self, s1b: S1bResult, s1a: Optional[S1aResult], ranking: Ranking, alpha: float, ic_mass: int, score: Optional[float]) -> S1dResult:
        if self.calibration is None:
            return self._not_calibrated(ranking, score)
        label = stratum_label("text" if s1a is not None else "terms", len(s1b.present), ic_mass, self.calibration.ic_mass_cuts_ic6)
        found = self.calibration.scores_for(label)
        if found is None:
            return self._not_calibrated(ranking, score)
        used, scores = found
        quantile = q_hat(scores, alpha)
        members = [d for d in ranking.diseases if conformal_set([(d.id, d.posterior)], quantile)]
        if len(members) == len(ranking.diseases) and len(ranking.diseases) < ranking.n_universe:
            raise ValueError("the ranking lists only diseases inside the conformal set, so its size is not exact; ask the engine for more diseases")
        size = len(members)
        if size == 0:
            return S1dResult(
                verdict="abstain", score=score, threshold=self.tau, reason_code=C.REASON_ABSTAIN_EMPTY, message=C.MSG_SET_EMPTY + self._tail(ranking),
                conformal_set=ConformalSet(size=0, alpha=alpha, stratum=used), next_evidence=self._next(ranking), selection_record=None,
            )
        if size <= self.k_max:
            genes = sorted({g for d in members for g in d.genes})
            return S1dResult(
                verdict="proceed", score=score, threshold=self.tau, reason_code=C.REASON_PROCEED_A, message=self._open_world(ranking),
                conformal_set=ConformalSet(diseases=[d.id for d in members], genes=genes, size=size, alpha=alpha, stratum=used),
                next_evidence=self._next(ranking),
                selection_record=SelectionRecord(stratum=used, n_cal=len(scores), q_hat=quantile, alpha_spent=alpha),
            )
        message = C.MSG_1D_HEAD.format(N=size) + self._tail(ranking)
        return S1dResult(
            verdict="abstain", score=score, threshold=self.tau, reason_code=C.REASON_ABSTAIN_A, message=message,
            conformal_set=ConformalSet(size=size, alpha=alpha, stratum=used), next_evidence=self._next(ranking), selection_record=None,
        )
