"""Split-conformal quantiles inside Mondrian strata (S01 section 4, 1d).

Nonconformity is 1 minus the posterior of the true disease. Within a stratum of `n` calibration cases, the quantile is the `k`-th smallest
score with `k = ceil((n + 1)(1 - alpha))`; when `k > n` it is 1.0 (the set holds every disease). The conformal set `C` holds the diseases whose
posterior is at least 1 minus that quantile. A stratum is (input regime, n_terms bin, IC-mass tertile); a stratum with fewer than
`min_stratum` calibration cases merges into a coarser one.

This module is the arithmetic only. The calibration cases and their scores come from a calibration run (ENG-166) that does not exist yet:
`GateCalibration` is the file format such a run would write, and the tests use a synthetic one that is labelled as such.
"""
from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Optional

from . import constants as C

CALIBRATION_FORMAT = "genoarch-gate-calibration"
WILDCARD = "*"


def n_terms_bin(n_terms: int) -> str:
    """The label of the n_terms bin: `n1-3`, `n4-6`, `n7-12`, `n13+` (and `n0` for none)."""
    for low, high, label in C.N_TERMS_BINS:
        if n_terms >= low and (high is None or n_terms <= high):
            return label
    return "n0"


def ic_tertile(ic_mass_ic6: int, cuts_ic6: Sequence[int]) -> str:
    """`low`, `mid` or `high` by the two cut points of the calibration (IC mass is the sum of the retained present terms' IC, in millionths)."""
    if ic_mass_ic6 < cuts_ic6[0]:
        return C.IC_TERTILES[0]
    return C.IC_TERTILES[1] if ic_mass_ic6 < cuts_ic6[1] else C.IC_TERTILES[2]


def stratum_label(regime: str, n_terms: int, ic_mass_ic6: int, cuts_ic6: Sequence[int]) -> str:
    """`regime|nbin|tertile`, for example `text|n4-6|mid` (the form of the worked example)."""
    return f"{regime}|{n_terms_bin(n_terms)}|{ic_tertile(ic_mass_ic6, cuts_ic6)}"


def quantile_rank(n: int, alpha: float) -> int:
    """`k = ceil((n + 1)(1 - alpha))`, with a small tolerance so that float noise (7.000000000000001 for 10 x 0.7) does not raise k."""
    return math.ceil((n + 1) * (1.0 - alpha) - C.QUANTILE_TOLERANCE)


def q_hat(sorted_scores: Sequence[float], alpha: float) -> float:
    """The split-conformal quantile of ascending nonconformity scores at error level `alpha`; 1.0 when `k` exceeds the number of scores."""
    if not 0.0 < alpha < 1.0:
        raise ValueError("alpha must be between 0 and 1")
    k = quantile_rank(len(sorted_scores), alpha)
    return 1.0 if k > len(sorted_scores) else float(sorted_scores[k - 1])


def in_set(posterior: float, quantile: float) -> bool:
    """A disease is in the conformal set when its nonconformity (1 minus posterior) is at most the quantile."""
    return (1.0 - posterior) <= quantile + C.CONFORMAL_TOLERANCE


def merge_candidates(label: str) -> list[str]:
    """The stratum labels to try, finest first: `a|b|c`, `a|b|*`, `a|*|*`, `*|*|*`."""
    regime, nbin, _tertile = label.split("|")
    return [label, f"{regime}|{nbin}|{WILDCARD}", f"{regime}|{WILDCARD}|{WILDCARD}", f"{WILDCARD}|{WILDCARD}|{WILDCARD}"]


def _matches(pattern: str, fine: str) -> bool:
    return all(p == WILDCARD or p == f for p, f in zip(pattern.split("|"), fine.split("|")))


@dataclass(frozen=True)
class GateCalibration:
    """What a calibration run hands to the gate: per fine stratum, the ascending nonconformity scores of its calibration cases.

    `ic_mass_cuts_ic6` are the two IC-mass tertile cut points in millionths. `tau` and `k_max` are optional operating points chosen by
    fixed-sequence testing on a tuning split that is disjoint from these calibration cases (S01 section 4)."""

    run_id: str
    ic_mass_cuts_ic6: tuple[int, int]
    strata: Mapping[str, tuple[float, ...]]
    min_stratum: int = C.MIN_STRATUM_CAL
    tau: Optional[float] = None
    k_max: Optional[int] = None

    def scores_for(self, label: str) -> Optional[tuple[str, list[float]]]:
        """The first label of `merge_candidates(label)` with at least `min_stratum` calibration cases, with its ascending scores; or None."""
        for candidate in merge_candidates(label):
            scores = sorted(s for fine, values in self.strata.items() if _matches(candidate, fine) for s in values)
            if len(scores) >= self.min_stratum:
                return candidate, scores
        return None

    @classmethod
    def from_dict(cls, doc: Mapping[str, Any]) -> "GateCalibration":
        """Read the JSON form (`to_dict`)."""
        if doc.get("format") != CALIBRATION_FORMAT:
            raise ValueError("not a gate calibration")
        cuts = doc["ic_mass_cuts_ic6"]
        if len(cuts) != 2 or cuts[0] > cuts[1]:
            raise ValueError("ic_mass_cuts_ic6 holds two ascending cut points")
        strata = {}
        for label, scores in doc["strata"].items():
            if any(not 0.0 <= s <= 1.0 for s in scores):
                raise ValueError("nonconformity scores are between 0 and 1")
            strata[label] = tuple(sorted(float(s) for s in scores))
        return cls(
            run_id=str(doc["run_id"]), ic_mass_cuts_ic6=(int(cuts[0]), int(cuts[1])), strata=strata,
            min_stratum=int(doc.get("min_stratum", C.MIN_STRATUM_CAL)), tau=doc.get("tau"), k_max=doc.get("k_max"),
        )

    def to_dict(self) -> dict[str, Any]:
        """The JSON form: format name, version 1, run id, IC-mass cut points, minimum stratum size, strata, and `tau` and `k_max` when set."""
        doc: dict[str, Any] = {
            "format": CALIBRATION_FORMAT, "version": 1, "run_id": self.run_id, "ic_mass_cuts_ic6": list(self.ic_mass_cuts_ic6),
            "min_stratum": self.min_stratum, "strata": {k: list(v) for k, v in sorted(self.strata.items())},
        }
        if self.tau is not None:
            doc["tau"] = self.tau
        if self.k_max is not None:
            doc["k_max"] = self.k_max
        return doc


def conformal_set(posteriors: Iterable[tuple[str, float]], quantile: float) -> list[str]:
    """Ids of the diseases whose posterior puts them in the set, in the order given."""
    return [disease for disease, posterior in posteriors if in_set(posterior, quantile)]
