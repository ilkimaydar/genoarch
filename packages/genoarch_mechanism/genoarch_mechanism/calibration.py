"""Score-to-LLR tables, their builder, Monte Carlo intervals and the conformal threshold (S06 sections 4.6 and 5; backlog tasks 9 and 10, offline parts).

A table maps one module's score to a calibrated log-likelihood ratio through ordered bins (section 5(a): isotonic over ordered bins, Jeffreys-smoothed,
"my pick"). The builder here runs on whatever labelled scores it is given; the data the specification names for the real tables (Phenopacket Store cases,
19 matched decoys per causal gene) are not available offline, so every table shipped with this package is hand-set and labelled SYNTHETIC. The ClinGen
score-to-LR recipe for splice scores [W23] was not read: no function here claims to implement it (UNVERIFIED, NOT BUILT).
The conformal rule is the one in the specification's demonstration script (S06_examples/family_calibration_demo.py, function `crc`): written from that
description, with the standard library only.
"""

from __future__ import annotations

import math
import random
from collections.abc import Iterable, Sequence
from typing import Annotated, Literal, Optional

from pydantic import Field, StringConstraints, model_validator

from .constants import CI_LEVEL, DEFAULT_MC_DRAWS, DEFAULT_MC_SEED, STACK_CORRELATION_LIMIT
from .models import Number, StrictModel, Token

Z80 = 1.2815515655446004
"""The 90th percentile of the standard normal, so an 80 percent interval is the mean plus or minus Z80 standard deviations."""


class Bin(StrictModel):
    """One score bin `[lo, hi)`; `lo` null means minus infinity and `hi` null plus infinity. `ci80` is the 80 percent interval of the bin's LLR."""

    id: Annotated[str, StringConstraints(pattern=r"^[A-Z][0-9]{1,3}$")]
    lo: Optional[Number] = None
    hi: Optional[Number] = None
    llr: Number
    ci80: tuple[Number, Number]

    @model_validator(mode="after")
    def _ordered(self) -> Bin:
        if self.lo is not None and self.hi is not None and not self.lo < self.hi:
            raise ValueError("a bin has lo below hi")
        if not self.ci80[0] <= self.llr <= self.ci80[1]:
            raise ValueError("the interval of a bin holds its LLR")
        return self


class ModuleTable(StrictModel):
    """The score-to-LLR table of one module. `label` says where the numbers come from; the tables of this package start with SYNTHETIC."""

    module: Token
    family: Literal["expression", "network", "organism", "variant_effect"]
    unit: Annotated[str, StringConstraints(min_length=2, max_length=80)]
    n_cal: Annotated[int, Field(ge=0)]
    label: Annotated[str, StringConstraints(min_length=8, max_length=300)]
    bins: tuple[Bin, ...]

    @model_validator(mode="after")
    def _bins_are_ordered_and_isotonic(self) -> ModuleTable:
        bins = self.bins
        if not bins:
            raise ValueError("a table has at least one bin")
        if bins[0].lo is not None or bins[-1].hi is not None:
            raise ValueError("the first bin starts at minus infinity and the last ends at plus infinity")
        for left, right in zip(bins, bins[1:]):
            if left.hi is None or right.lo is None or left.hi != right.lo:
                raise ValueError("bins are contiguous")
            if right.llr < left.llr:
                raise ValueError("LLR does not fall as the score rises (isotonic)")
        if len({b.id for b in bins}) != len(bins):
            raise ValueError("bin ids are distinct")
        return self

    def lookup(self, score: float) -> Bin:
        """The bin that holds `score`. A score that is not a finite number is refused."""
        if isinstance(score, bool) or not isinstance(score, (int, float)) or not math.isfinite(score):
            raise ValueError("a score is a finite number")
        for item in self.bins:
            if (item.lo is None or score >= item.lo) and (item.hi is None or score < item.hi):
                return item
        raise AssertionError("bins cover the whole line")  # unreachable: validated contiguous from -inf to +inf


class StratumTable(StrictModel):
    """Calibration cases of one stratum (principal HPO organ-system branch, section 5(b)): the total LLR of each causal gene of a solved case."""

    name: Token
    n_cal: Annotated[int, Field(ge=0)]
    causal_llrs: tuple[Number, ...]

    @model_validator(mode="after")
    def _count_matches(self) -> StratumTable:
        if len(self.causal_llrs) != self.n_cal:
            raise ValueError("n_cal equals the number of causal LLRs")
        return self


class CalibrationTables(StrictModel):
    """All calibration data a run needs. `family_residual_correlation` is the largest residual correlation between family LLRs on the calibration set."""

    label: Annotated[str, StringConstraints(min_length=8, max_length=300)]
    modules: dict[Token, ModuleTable]
    strata: dict[Token, StratumTable]
    family_residual_correlation: Optional[Annotated[float, Field(ge=-1.0, le=1.0)]] = None

    @model_validator(mode="after")
    def _keys_match(self) -> CalibrationTables:
        for key, table in self.modules.items():
            if key != table.module:
                raise ValueError("a module table is stored under its module name")
        for key, table in self.strata.items():
            if key != table.name:
                raise ValueError("a stratum table is stored under its name")
        return self

    def needs_stack(self) -> bool:
        """True when the residual correlation is above the section 4.6 limit, so a plain sum of family LLRs is not admissible (the stack is not built)."""
        corr = self.family_residual_correlation
        return corr is not None and corr > STACK_CORRELATION_LIMIT


# --------------------------------------------------------------------------------------------------------- conformal threshold


def conformal_index(n: int, alpha: float) -> int:
    """`kmax`: how many calibration positives may fall below the threshold, floor(alpha (n + 1)) - 1 (the demonstration's rule). -1 means no
    threshold exists."""
    if n < 0 or not 0 < alpha < 1:
        raise ValueError("n is not negative and alpha lies in (0, 1)")
    return math.floor(alpha * (n + 1) + 1e-12) - 1


def conformal_threshold(causal_scores: Sequence[float], alpha: float) -> Optional[float]:
    """The score below which a gene is labelled implausible: the (kmax + 1)-th smallest causal score minus 1e-9, or None when n is too small for alpha.

    The expected miss rate on exchangeable test cases is (kmax + 1) / (n + 1), which is at most alpha (tested). Exchangeability fails for S06 because it sees
    candidates after S01 to S05 (section 5, Bias); the guarantee is then a design target, not a measured property.
    """
    kmax = conformal_index(len(causal_scores), alpha)
    if kmax < 0:
        return None
    return sorted(causal_scores)[kmax] - 1e-9


def miss_rate_bound(n: int, alpha: float) -> Optional[float]:
    """(kmax + 1) / (n + 1), the exact expected miss rate under exchangeability; None when no threshold exists."""
    kmax = conformal_index(n, alpha)
    return None if kmax < 0 else (kmax + 1) / (n + 1)


# ------------------------------------------------------------------------------------------------------------ Monte Carlo


def _normals(rng: random.Random, count: int) -> list[float]:
    """Standard normal draws by Box-Muller from `random()` (stable across Python versions, unlike gauss)."""
    out: list[float] = []
    while len(out) < count:
        u1, u2 = 1.0 - rng.random(), rng.random()
        radius = math.sqrt(-2.0 * math.log(u1))
        out.extend((radius * math.cos(2 * math.pi * u2), radius * math.sin(2 * math.pi * u2)))
    return out[:count]


def percentile(sorted_values: Sequence[float], q: float) -> float:
    """Linear-interpolated percentile `q` in [0, 1] of an ascending list."""
    if not sorted_values:
        raise ValueError("no values")
    pos = q * (len(sorted_values) - 1)
    low, high = math.floor(pos), math.ceil(pos)
    return sorted_values[low] + (sorted_values[high] - sorted_values[low]) * (pos - low)


def sd_of(ci80: tuple[float, float]) -> float:
    """The standard deviation of a normal whose 80 percent interval is `ci80`."""
    return max(ci80[1] - ci80[0], 0.0) / (2 * Z80)


def combine_interval(
    families: Sequence[Sequence[tuple[float, tuple[float, float]]]], seed: str, draws: int = DEFAULT_MC_DRAWS, level: float = CI_LEVEL
) -> tuple[float, float]:
    """80 percent interval of the sum over families of the mean over each family's modules (section 4.6), by Monte Carlo over normal bin posteriors.

    Each module is `(llr, ci80)`; its posterior is taken as a normal with that mean and the standard deviation the interval implies. `seed` is a string, so
    one gene always gets the same draws whatever the order of the other genes. With one family of one module the module's own interval is returned.
    """
    if not families or any(not group for group in families):
        raise ValueError("every family has at least one module")
    if len(families) == 1 and len(families[0]) == 1:
        return families[0][0][1]
    rng = random.Random(seed)
    totals = [0.0] * draws
    for group in families:
        mean = [0.0] * draws
        for llr, ci in group:
            sd = sd_of(ci)
            normals = _normals(rng, draws)
            for i in range(draws):
                mean[i] += (llr + sd * normals[i]) / len(group)
        for i in range(draws):
            totals[i] += mean[i]
    totals.sort()
    tail = (1.0 - level) / 2
    return percentile(totals, tail), percentile(totals, 1.0 - tail)


# ----------------------------------------------------------------------------------------------------------------- builder


def _isotonic_groups(smoothed_pos: list[float], smoothed_neg: list[float]) -> list[list[int]]:
    """Pool adjacent bins until the LLR does not fall as the score rises (pool adjacent violators). Returns groups of bin indices."""
    groups = [[i] for i in range(len(smoothed_pos))]

    def llr_of(group: list[int]) -> float:
        return math.log(sum(smoothed_pos[i] for i in group) / sum(smoothed_neg[i] for i in group))

    changed = True
    while changed:
        changed = False
        for i in range(len(groups) - 1):
            if llr_of(groups[i]) > llr_of(groups[i + 1]):
                groups[i : i + 2] = [groups[i] + groups[i + 1]]
                changed = True
                break
    return groups


def fit_bin_table(
    module: str,
    family: str,
    unit: str,
    causal_scores: Iterable[float],
    decoy_scores: Iterable[float],
    cuts: Sequence[float],
    label: str,
    *,
    id_prefix: str,
    seed: str = str(DEFAULT_MC_SEED),
    draws: int = DEFAULT_MC_DRAWS,
) -> ModuleTable:
    """Fit a score-to-LLR table: bin the scores at `cuts`, smooth the counts with Jeffreys' 0.5, pool adjacent violators, and take the 80 percent interval of
    each pooled bin's LLR from Dirichlet posteriors by Monte Carlo (section 5(a)). `n_cal` is the number of gene-disease pairs, causal plus decoy.
    """
    causal, decoys = list(causal_scores), list(decoy_scores)
    cut_list = list(cuts)
    if not causal or not decoys:
        raise ValueError("both causal and decoy scores are needed")
    if any(b <= a for a, b in zip(cut_list, cut_list[1:])) or any(not math.isfinite(c) for c in cut_list):
        raise ValueError("cuts are finite and strictly increasing")
    k = len(cut_list) + 1

    def counts(values: list[float]) -> list[int]:
        out = [0] * k
        for value in values:
            out[sum(1 for c in cut_list if value >= c)] += 1
        return out

    pos, neg = counts(causal), counts(decoys)
    smoothed_pos = [(c + 0.5) / (len(causal) + 0.5 * k) for c in pos]
    smoothed_neg = [(c + 0.5) / (len(decoys) + 0.5 * k) for c in neg]
    groups = _isotonic_groups(smoothed_pos, smoothed_neg)
    rng = random.Random(f"{seed}:{module}")

    def dirichlet(alpha: list[float]) -> list[float]:
        draw = [rng.gammavariate(a, 1.0) for a in alpha]
        total = sum(draw)
        return [d / total for d in draw]

    samples: list[list[float]] = [[] for _ in groups]
    for _ in range(draws):
        p, q = dirichlet([c + 0.5 for c in pos]), dirichlet([c + 0.5 for c in neg])
        for g, members in enumerate(groups):
            samples[g].append(math.log(sum(p[i] for i in members) / sum(q[i] for i in members)))
    bins: list[Bin] = []
    for g, members in enumerate(groups):
        lo = None if members[0] == 0 else cut_list[members[0] - 1]
        hi = None if members[-1] == k - 1 else cut_list[members[-1]]
        ordered = sorted(samples[g])
        llr = math.log(sum(smoothed_pos[i] for i in members) / sum(smoothed_neg[i] for i in members))
        ci = (min(percentile(ordered, 0.1), llr), max(percentile(ordered, 0.9), llr))
        bins.append(Bin(id=f"{id_prefix}{g + 1}", lo=lo, hi=hi, llr=round(llr, 4), ci80=(round(ci[0], 4), round(ci[1], 4))))
    return ModuleTable(module=module, family=family, unit=unit, n_cal=len(causal) + len(decoys), label=label, bins=tuple(bins))  # type: ignore[arg-type]


def max_residual_correlation(columns: dict[str, Sequence[float]]) -> float:
    """The largest absolute Pearson correlation between two family LLR columns of one calibration set (section 4.6 asks whether it exceeds 0.3)."""
    names = sorted(columns)
    best = 0.0
    for i, a in enumerate(names):
        for b in names[i + 1 :]:
            xs, ys = columns[a], columns[b]
            if len(xs) != len(ys) or len(xs) < 3:
                raise ValueError("columns have the same length, at least three")
            mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
            sxx = sum((x - mx) ** 2 for x in xs)
            syy = sum((y - my) ** 2 for y in ys)
            if sxx == 0 or syy == 0:
                continue
            best = max(best, abs(sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / math.sqrt(sxx * syy)))
    return best
