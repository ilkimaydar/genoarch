"""Calibrator artefacts, their application and a synthetic-data fitting recipe (backlog tasks 6 and 9, research use only).

What the spec fixes (section 5): isotonic regression per predictor, then a split-conformal lower bound, Mondrian strata (pLDDT band by predictor by
short-sequence flag for C1; tier and pocket size for C2), and a gate that compares the lower bound with 1 - alpha.

What the spec leaves open and this module picks (all UNVERIFIED, listed in the README):
* the lower bound is the textbook one-sided split-conformal residual bound: with calibration scores s = p_hat - y in a stratum of n points, take the
  k-th smallest with k = ceil((n + 1)(1 - alpha)) and report p_lower = clip(p_hat - s_k); when k > n the bound is vacuous and p_lower is 0;
* the isotonic curve is a list of knots interpolated linearly and clipped at both ends;
* band edges and the pocket-size edges are data inside the artefact, never constants in the code.

`fit_c1` and `fit_isotonic` exist so a calibration wave can reuse them; this package has only run them on SYNTHETIC rows. No real calibration has
been done, so every artefact in the examples says `synthetic: true` and its numbers say nothing about real structures.
"""

import bisect
import hashlib
import math
from collections.abc import Sequence
from datetime import date
from typing import Literal

from pydantic import Field, field_validator, model_validator

from .contract import Base, Prob
from .geometry import PairRecord

Estimand = Literal["p_local_lddt_ge_tau", "p_true_ligand_site"]


class Bin(Base):
    """One bin of a stratifying dimension: lower <= value < upper (the last bin of a dimension also takes its upper edge)."""

    name: str
    lower: float
    upper: float
    low: bool = False  # for the pLDDT dimension: counts as a low band and raises the flag `low_plddt_band`

    @model_validator(mode="after")
    def _ordered(self) -> "Bin":
        if not self.lower < self.upper:
            raise ValueError("a bin needs lower < upper")
        return self


class Stratum(Base):
    n: int = Field(ge=0)
    scores: list[float] = []  # ascending nonconformity scores p_hat - y on the calibration split

    @model_validator(mode="after")
    def _consistent(self) -> "Stratum":
        if len(self.scores) != self.n or self.scores != sorted(self.scores):
            raise ValueError("scores must be ascending and as many as n")
        return self


class Calibrator(Base):
    calibration_id: str
    synthetic: bool
    estimand: Estimand
    tau: float | None = None
    window_angstrom: float | None = None
    method: str
    data: str  # what the artefact was fitted on, in words (for a synthetic artefact: how the rows were made)
    created: date
    curves: dict[str, list[tuple[float, Prob]]]  # isotonic knots (x, p_hat) per curve key (a predictor for C1, a detector for C2)
    bins: dict[str, list[Bin]] = {}  # dimension name to its bins ("plddt" for C1, "size" for C2)
    strata: dict[str, Stratum] = {}

    @field_validator("curves")
    @classmethod
    def _monotone(cls, curves: dict[str, list[tuple[float, float]]]) -> dict[str, list[tuple[float, float]]]:
        for key, knots in curves.items():
            if not knots:
                raise ValueError(f"curve {key!r} has no knots")
            xs = [k[0] for k in knots]
            ys = [k[1] for k in knots]
            if xs != sorted(xs) or ys != sorted(ys):
                raise ValueError(f"curve {key!r} must be non-decreasing in x and in p_hat")
        return curves

    @field_validator("bins")
    @classmethod
    def _contiguous(cls, bins: dict[str, list[Bin]]) -> dict[str, list[Bin]]:
        for dim, items in bins.items():
            for left, right in zip(items, items[1:]):
                if left.upper != right.lower:
                    raise ValueError(f"bins of {dim!r} must be contiguous and ascending")
        return bins

    def bin_of(self, dimension: str, value: float) -> Bin | None:
        """The bin holding `value`, or None when the dimension is unknown or the value lies outside every bin."""
        items = self.bins.get(dimension, [])
        for idx, item in enumerate(items):
            last = idx == len(items) - 1
            if item.lower <= value < item.upper or (last and value == item.upper):
                return item
        return None

    def p_hat(self, curve: str, x: float) -> float | None:
        """The isotonic estimate at `x` for the named curve, or None when the artefact has no such curve."""
        knots = self.curves.get(curve)
        return None if knots is None else round(interpolate(knots, x), 6)

    def p_lower(self, stratum: str, p_hat: float, alpha: float) -> float | None:
        """The conformal lower bound for a stratum at error budget `alpha`, or None when the artefact has no such stratum."""
        found = self.strata.get(stratum)
        return None if found is None else round(conformal_lower(p_hat, found.scores, alpha), 6)


def interpolate(knots: Sequence[tuple[float, float]], x: float) -> float:
    """Piecewise-linear interpolation through ascending knots, clipped to the first and last value outside the range."""
    xs = [k[0] for k in knots]
    if x <= xs[0]:
        return knots[0][1]
    if x >= xs[-1]:
        return knots[-1][1]
    hi = bisect.bisect_right(xs, x)
    (x0, y0), (x1, y1) = knots[hi - 1], knots[hi]
    return y0 if x1 == x0 else y0 + (y1 - y0) * (x - x0) / (x1 - x0)


def conformal_lower(p_hat: float, scores: Sequence[float], alpha: float) -> float:
    """One-sided split-conformal lower bound on a probability estimate (see the module note); never above `p_hat`, never below 0."""
    n = len(scores)
    k = math.ceil(round((n + 1) * (1 - alpha), 9))
    if k > n or k < 1:
        return 0.0 if k > n else p_hat
    return max(0.0, min(p_hat, p_hat - scores[k - 1]))


def fit_isotonic(xs: Sequence[float], ys: Sequence[float]) -> list[tuple[float, float]]:
    """Non-decreasing least-squares fit by pooling adjacent violators; returns knots (a pooled block gives its first and last x with one value)."""
    if len(xs) != len(ys) or not xs:
        raise ValueError("xs and ys must be non-empty and of equal length")
    grouped: dict[float, list[float]] = {}
    for x, y in sorted(zip(xs, ys)):
        grouped.setdefault(x, []).append(y)
    blocks: list[list[float]] = []  # [sum_y, weight, x_min, x_max]
    for x in sorted(grouped):
        blocks.append([math.fsum(grouped[x]), float(len(grouped[x])), x, x])
        while len(blocks) > 1 and blocks[-2][0] / blocks[-2][1] > blocks[-1][0] / blocks[-1][1]:
            top = blocks.pop()
            blocks[-1] = [blocks[-1][0] + top[0], blocks[-1][1] + top[1], blocks[-1][2], top[3]]
    knots: list[tuple[float, float]] = []
    for total, weight, x_min, x_max in blocks:
        value = total / weight
        knots.append((x_min, value))
        if x_max != x_min:
            knots.append((x_max, value))
    return knots


def in_calibration_split(row_id: str, percent: int) -> bool:
    """Deterministic split: a row belongs to the calibration part when the first 32 bits of the SHA-256 of its id fall in the lowest `percent` of 100."""
    return int(hashlib.sha256(row_id.encode("utf-8")).hexdigest()[:8], 16) % 100 < percent


def fit_c1(
    pairs: Sequence[PairRecord],
    *,
    predictor: str,
    bins: Sequence[Bin],
    short_sequence: bool,
    tau: float,
    window_angstrom: float,
    calibration_id: str,
    created: date,
    data: str,
    calibration_percent: int = 50,
    synthetic: bool = True,
) -> Calibrator:
    """Fit a C1 artefact from pairs: one isotonic curve for the predictor on the fit part, one stratum per pLDDT band on the calibration part.

    The split is by pair id (every residue of a pair goes to one side), so residues of one pair never sit on both sides. The strata key is
    `<predictor>|<band>|short` or `<predictor>|<band>|long`. Raises ValueError when the fit part is empty.
    """
    fit_x: list[float] = []
    fit_y: list[float] = []
    calib: list[tuple[float, int]] = []
    for pair in pairs:
        target = calib if in_calibration_split(pair.pair_id, calibration_percent) else None
        for res in pair.residues:
            if target is None:
                fit_x.append(res.window_plddt)
                fit_y.append(float(res.y))
            else:
                target.append((res.window_plddt, res.y))
    if not fit_x:
        raise ValueError("the fit part is empty: supply more pairs or lower calibration_percent")
    knots = fit_isotonic(fit_x, fit_y)
    scores: dict[str, list[float]] = {}
    suffix = "short" if short_sequence else "long"
    for x, y in calib:
        band = next((b for idx, b in enumerate(bins) if b.lower <= x < b.upper or (idx == len(bins) - 1 and x == b.upper)), None)
        if band is not None:
            scores.setdefault(f"{predictor}|{band.name}|{suffix}", []).append(interpolate(knots, x) - y)
    strata = {key: Stratum(n=len(vals), scores=sorted(vals)) for key, vals in sorted(scores.items())}
    return Calibrator(
        calibration_id=calibration_id,
        synthetic=synthetic,
        estimand="p_local_lddt_ge_tau",
        tau=tau,
        window_angstrom=window_angstrom,
        method="isotonic regression, then split-conformal lower bound with Mondrian strata (section 5; bound formula is a package pick)",
        data=data,
        created=created,
        curves={predictor: knots},
        bins={"plddt": list(bins)},
        strata=strata,
    )


class CalibratorRegistry:
    """Immutable-by-id store of calibrator artefacts (backlog task 6): a registered id is never replaced."""

    def __init__(self, calibrators: Sequence[Calibrator] = ()) -> None:
        self._items: dict[str, Calibrator] = {}
        for item in calibrators:
            self.register(item)

    def register(self, calibrator: Calibrator) -> None:
        if calibrator.calibration_id in self._items:
            raise ValueError(f"calibrator {calibrator.calibration_id!r} is already registered; ids are never reused")
        self._items[calibrator.calibration_id] = calibrator

    def get(self, calibration_id: str) -> Calibrator | None:
        return self._items.get(calibration_id)

    def find(self, estimand: str, curve: str) -> Calibrator | None:
        """The registered calibrator for an estimand that has a curve of this name; ties go to the lowest id (package pick)."""
        for key in sorted(self._items):
            item = self._items[key]
            if item.estimand == estimand and curve in item.curves:
                return item
        return None

    def ids(self) -> list[str]:
        return sorted(self._items)

    def __len__(self) -> int:
        return len(self._items)
