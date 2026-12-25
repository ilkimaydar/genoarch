"""Calibration machinery of S04 section 5, offline and on supplied reference cases only (backlog S4-13, the code part).

What is built: one-sided Clopper-Pearson bounds with no dependency (bisection on the binomial tail), the error-free counts the specification computes,
a fixed-sequence test over point thresholds in the spirit of Learn then Test (the specification calls it "my application"), isotonic regression of the
probability of a positive reference label on the point total (pool adjacent violators), Mondrian classes, and a table that the engine uses as its gate.

What is not built: the reference sets themselves (ClinVar archives and a two-star-or-better label set are a download, and their archive paths are UNVERIFIED),
temporal and gene-disjoint validation, and any fit on real labels. A table built here from synthetic cases proves the code, not a property of the data.
A table also carries no guarantee beyond its own reference set: laboratory-labelled variants are not representative of unlabelled ones
(S04 section 5).

Conventions: "positive" is a pathogenic-direction reference label (P or LP), "negative" a benign-direction one (B or LB). Rules and targets follow
S04 section 5:
`P` 0.99 (10 points or more), `LP_or_P` 0.90 (6 points or more), `LB_or_B` 0.90 (-1 or fewer), `B` 0.99 (-7 or fewer).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Iterable, Optional

from .points import TARGETS

CONFIDENCE = 0.95
RULES: dict[str, dict[str, Any]] = {
    "P": {"direction": "path", "target": TARGETS["P"], "floor": 10, "tier": "P"},
    "LP_or_P": {"direction": "path", "target": TARGETS["LP_or_P"], "floor": 6, "tier": "LP"},
    "LB_or_B": {"direction": "ben", "target": TARGETS["LB_or_B"], "floor": -1, "tier": "LB"},
    "B": {"direction": "ben", "target": TARGETS["B"], "floor": -7, "tier": "B"},
}
SEQUENCE_DEPTH = 6  # thresholds tried per rule, from the published floor towards the strict side by at most this many points


def _log_pmf(n: int, i: int, p: float) -> float:
    return math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * math.log(p) + (n - i) * math.log1p(-p)


def _tail_at_least(k: int, n: int, p: float) -> float:
    """P(X >= k) for X binomial(n, p), 0 < p < 1."""
    if k <= 0:
        return 1.0
    if k > n:
        return 0.0
    return min(1.0, math.fsum(math.exp(_log_pmf(n, i, p)) for i in range(k, n + 1)))


def cp_lower(k: int, n: int, conf: float = CONFIDENCE) -> float:
    """One-sided Clopper-Pearson lower bound on a proportion, k successes in n trials (0 when k is 0)."""
    if not 0 <= k <= n or n < 1 or not 0.0 < conf < 1.0:
        raise ValueError("need 0 <= k <= n, n >= 1 and 0 < conf < 1")
    if k == 0:
        return 0.0
    alpha = 1.0 - conf
    if k == n:
        return alpha ** (1.0 / n)
    lo, hi = 0.0, 1.0
    for _ in range(80):
        mid = (lo + hi) / 2.0
        if _tail_at_least(k, n, mid) < alpha:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0


def cp_upper(k: int, n: int, conf: float = CONFIDENCE) -> float:
    """One-sided Clopper-Pearson upper bound on a proportion (1 when k equals n)."""
    if not 0 <= k <= n or n < 1 or not 0.0 < conf < 1.0:
        raise ValueError("need 0 <= k <= n, n >= 1 and 0 < conf < 1")
    if k == n:
        return 1.0
    alpha = 1.0 - conf
    if k == 0:
        return 1.0 - alpha ** (1.0 / n)
    lo, hi = 0.0, 1.0
    for _ in range(80):
        mid = (lo + hi) / 2.0
        if 1.0 - _tail_at_least(k + 1, n, mid) > alpha:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0


def n_zero_error(target: float, conf: float = CONFIDENCE) -> int:
    """Error-free firm calls needed to certify precision of at least `target` at confidence `conf` (29 for 0.90 and 299 for 0.99 at 95%)."""
    if not 0.0 < target < 1.0:
        raise ValueError("target must be inside (0, 1)")
    return math.ceil(math.log(1.0 - conf) / math.log(target))


def max_errors(n: int, target: float, conf: float = CONFIDENCE) -> int:
    """Most errors among `n` firm calls that still certify precision >= `target` (-1 when even zero errors do not)."""
    best = -1
    for errors in range(n + 1):
        if cp_lower(n - errors, n, conf) >= target:
            best = errors
        else:
            break
    return best


@dataclass(frozen=True)
class ReferenceCase:
    """One reference variant: its point total, whether its reference label is in the pathogenic direction, and its Mondrian class."""

    points: int
    positive: bool
    klass: str


def mondrian_class(variant_type: str, mechanism: str, predictor_profile: str) -> str:
    """Class key: variant type x mechanism x predictor profile (S04 section 5 b)."""
    return "|".join((variant_type, mechanism, predictor_profile))


@dataclass(frozen=True)
class ThresholdTest:
    """One step of a fixed sequence: calls at this threshold, how many were right, the lower bound, and whether "precision below target" was rejected."""

    threshold: int
    n: int
    k: int
    lower: float
    passed: bool

    def to_dict(self) -> dict[str, Any]:
        return {"threshold": self.threshold, "n": self.n, "k": self.k, "lower": round(self.lower, 6), "passed": self.passed}


def fixed_sequence(cases: Iterable[ReferenceCase], rule: str, alpha: float = 0.05) -> list[ThresholdTest]:
    """Test thresholds from the strict side to the published floor, stopping at the first failure (the failing step is kept, `passed` False).

    A call at threshold t is every case with points >= t (path rules) or <= t (benign rules); it is right when its label has that direction. With the
    fixed order, no multiplicity correction is needed (the property fixed-sequence testing has). The depth of the sequence is a pick of this package.
    """
    spec = RULES[rule]
    pool = list(cases)
    floor = spec["floor"]
    steps = range(floor + SEQUENCE_DEPTH, floor - 1, -1) if spec["direction"] == "path" else range(floor - SEQUENCE_DEPTH, floor + 1)
    out: list[ThresholdTest] = []
    for threshold in steps:
        chosen = [c for c in pool if (c.points >= threshold if spec["direction"] == "path" else c.points <= threshold)]
        n = len(chosen)
        if n == 0:
            continue  # an empty step tests nothing and does not end the sequence
        k = sum(1 for c in chosen if c.positive == (spec["direction"] == "path"))
        lower = cp_lower(k, n, 1.0 - alpha)
        passed = lower >= spec["target"]
        out.append(ThresholdTest(threshold, n, k, lower, passed))
        if not passed:
            break
    return out


def validated_threshold(tests: list[ThresholdTest]) -> Optional[int]:
    """The most lenient threshold that passed before the first failure, or None when the first step already failed."""
    passed = [t.threshold for t in tests if t.passed]
    return passed[-1] if passed else None


@dataclass(frozen=True)
class Block:
    """One pooled block of an isotonic fit: a range of point totals with one fitted proportion."""

    lo: int
    hi: int
    k: int
    n: int

    @property
    def value(self) -> float:
        return self.k / self.n


def fit_isotonic(counts: dict[int, tuple[int, int]]) -> list[Block]:
    """Pool adjacent violators over point totals (ascending), weights n, values k/n; returns blocks whose values do not decrease."""
    blocks: list[Block] = [Block(p, p, k, n) for p, (k, n) in sorted(counts.items()) if n > 0]
    out: list[Block] = []
    for block in blocks:
        out.append(block)
        while len(out) >= 2 and out[-2].value > out[-1].value:
            right, left = out.pop(), out.pop()
            out.append(Block(left.lo, right.hi, left.k + right.k, left.n + right.n))
    return out


def predict_isotonic(blocks: list[Block], points: int) -> Optional[dict[str, Any]]:
    """Fitted proportion with one-sided 95% bounds for a point total inside the observed range; None outside it (no extrapolation)."""
    for block in blocks:
        if block.lo <= points <= block.hi:
            return {"value": round(block.value, 4), "lo95": round(cp_lower(block.k, block.n), 4), "hi95": round(cp_upper(block.k, block.n), 4), "n": block.n}
    return None


@dataclass(frozen=True)
class GateResult:
    """Outcome of the calibration gate for one firm tier: issued or not, and the numbers the message needs."""

    issued: bool
    lb: Optional[float]
    target: float
    n: int


class CalibrationTable:
    """Per Mondrian class: the fixed-sequence tests of each rule and the isotonic blocks. Built by `fit_table`; JSON round trip by `to_dict`/`from_dict`."""

    def __init__(self, table_id: str, asof: str, classes: dict[str, dict[str, Any]]):
        self.table_id, self.asof, self.classes = table_id, asof, classes

    def gate(self, klass: str, tier: str, total: int) -> GateResult:
        """May a firm tier be issued for this class and point total? Needs a validated threshold that the total meets (S04 section 5)."""
        rule = {"P": "P", "LP": "LP_or_P", "LB": "LB_or_B", "B": "B"}[tier]
        target = RULES[rule]["target"]
        entry = self.classes.get(klass)
        if entry is None or not entry["rules"].get(rule):
            return GateResult(False, None, target, 0)
        tests = [ThresholdTest(**t) for t in entry["rules"][rule]]
        shown = next((t for t in tests if t.threshold == total), tests[-1])
        threshold = validated_threshold(tests)
        meets = threshold is not None and (total >= threshold if RULES[rule]["direction"] == "path" else total <= threshold)
        return GateResult(meets, shown.lower, target, shown.n)

    def probability(self, klass: str, total: int) -> Optional[dict[str, Any]]:
        """The calibrated probability block for a class and total, or None (no map, class unknown, or total outside the observed range)."""
        entry = self.classes.get(klass)
        if entry is None or not entry.get("isotonic"):
            return None
        return predict_isotonic([Block(**b) for b in entry["isotonic"]], total)

    def to_dict(self) -> dict[str, Any]:
        return {"table_id": self.table_id, "asof": self.asof, "classes": self.classes}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "CalibrationTable":
        return cls(data["table_id"], data["asof"], data["classes"])


def fit_table(cases: Iterable[ReferenceCase], *, table_id: str, asof: str, alpha: float = 0.05) -> CalibrationTable:
    """Fit a table on reference cases (synthetic in this repository). Fixed-sequence tests for the four rules and an isotonic map, per Mondrian class."""
    by_class: dict[str, list[ReferenceCase]] = {}
    for case in cases:
        by_class.setdefault(case.klass, []).append(case)
    classes: dict[str, dict[str, Any]] = {}
    for klass, members in sorted(by_class.items()):
        counts: dict[int, tuple[int, int]] = {}
        for case in members:
            k, n = counts.get(case.points, (0, 0))
            counts[case.points] = (k + (1 if case.positive else 0), n + 1)
        classes[klass] = {
            "rules": {rule: [t.to_dict() for t in fixed_sequence(members, rule, alpha)] for rule in RULES},
            "isotonic": [{"lo": b.lo, "hi": b.hi, "k": b.k, "n": b.n} for b in fit_isotonic(counts)],
            "n": len(members),
        }
    return CalibrationTable(table_id, asof, classes)
