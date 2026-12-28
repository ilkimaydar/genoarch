"""Genome-build detection from file content (S02 sections 4.3 and 5, task T-05): an exact binomial test, not a learned model.

Per build b: hits n_b are the records that sit at a site of that build's probe panel, mismatches x_b the hits whose first REF base differs from the panel base.
Build b is rejected when P(Bin(n_b, eps0) >= x_b) <= alpha, and is supported when n_b >= n_min and it is not rejected. `n_min` is the smallest n from which
a wrong build that matches with probability at most p_cap is accepted with probability at most beta for every larger n up to 3,000 (S02 section 5 computed
its table that way; `n_min_table` reproduces all six cells of it, and a test pins them).

Pure functions, no clock, no network. The probe panel itself is a synthetic stand-in (task T-04, the real panel builder, is flagged LICENCE and not built).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache
from typing import Optional

from .models import BUILDS, BuildDesign, BuildEvidence, BuildReport, QcThresholds

N_MAX = 3000  # S02 section 5: "computed here for n up to 3,000"


def _log_pmf(n: int, i: int, p: float) -> float:
    return math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * math.log(p) + (n - i) * math.log1p(-p)


def _sum_up(n: int, k: int, p: float) -> float:
    term = math.exp(_log_pmf(n, k, p))
    total, i = 0.0, k
    while True:
        total += term
        if i >= n or term <= total * 1e-17:
            return total
        term *= (n - i) / (i + 1) * p / (1 - p)
        i += 1


def _sum_down(n: int, k: int, p: float) -> float:
    term = math.exp(_log_pmf(n, k, p))
    total, i = 0.0, k
    while True:
        total += term
        if i <= 0 or term <= total * 1e-17:
            return total
        term *= i / (n - i + 1) * (1 - p) / p
        i -= 1


def binom_sf(n: int, k: int, p: float) -> float:
    """P(X >= k) for X ~ Bin(n, p), summed from the side away from the mode so small tails stay accurate."""
    if not 0.0 < p < 1.0:
        raise ValueError("p must lie strictly between 0 and 1")
    if k <= 0:
        return 1.0
    if k > n:
        return 0.0
    if k > n * p:
        return min(1.0, _sum_up(n, k, p))
    return max(0.0, 1.0 - _sum_down(n, k - 1, p))


def binom_cdf(n: int, c: int, p: float) -> float:
    """P(X <= c) for X ~ Bin(n, p)."""
    if c < 0:
        return 0.0
    if c >= n:
        return 1.0
    if c < n * p:
        return min(1.0, _sum_down(n, c, p))
    return max(0.0, 1.0 - _sum_up(n, c + 1, p))


def accepted_max(n: int, eps0: float, alpha: float, start: int = 0) -> int:
    """The largest mismatch count x with P(Bin(n, eps0) >= x) > alpha: a build with that many mismatches or fewer is not rejected.

    `start` may be any count already known to be accepted (the value for a smaller n is: it never decreases with n), which saves the walk from zero.
    """
    x = start
    while x + 1 <= n and binom_sf(n, x + 1, eps0) > alpha:
        x += 1
    return x


@lru_cache(maxsize=64)
def n_min_table(eps0: float, p_cap: float, alpha: float = 1e-6, beta: float = 1e-6, n_max: int = N_MAX) -> tuple[int, int]:
    """`(n_min, largest accepted mismatch count at n_min)`; S02 section 5 prints this pair in each cell of its table."""
    last_bad = 0
    accepted: dict[int, int] = {}
    c = 0
    for n in range(1, n_max + 1):
        c = accepted_max(n, eps0, alpha, start=c)  # non-decreasing in n, so each n continues from the previous count
        accepted[n] = c
        if binom_cdf(n, c, 1.0 - p_cap) > beta:
            last_bad = n
    n0 = last_bad + 1
    if n0 > n_max:
        raise ValueError("no n up to the limit satisfies the bound")
    return n0, accepted[n0]


def round_sig(value: float, digits: int = 3) -> float:
    """Three significant digits, the rounding the S02 worked example uses for `p_reject` (0.00118, 3.15e-05, 0.998)."""
    return float(f"{value:.{digits}g}")


@dataclass(frozen=True)
class PanelHit:
    contig: str
    pos: int
    ref_first_base: str


@dataclass(frozen=True)
class BuildTest:
    """The outcome of the content test for all builds, before the header and the declaration are weighed in."""

    design: BuildDesign
    evidence: dict[str, BuildEvidence]
    supported: tuple[str, ...]


def test_builds(records: Sequence[PanelHit], panel: dict[str, dict[tuple[str, int], str]], th: QcThresholds) -> BuildTest:
    """Count hits and mismatches per build and apply the exact test. `panel[build][(contig, pos)]` is the panel REF base of that build."""
    n_min, _ = n_min_table(th.eps0, th.p_cap, th.alpha_build, th.beta_build)
    evidence: dict[str, BuildEvidence] = {}
    supported: list[str] = []
    for build in BUILDS:
        sites = panel.get(build, {})
        hits = mismatches = 0
        for record in records:
            base = sites.get((record.contig, record.pos))
            if base is None:
                continue
            hits += 1
            if record.ref_first_base != base:
                mismatches += 1
        p = binom_sf(hits, mismatches, th.eps0) if hits else 1.0
        rejected = p <= th.alpha_build
        ok = hits >= n_min and not rejected
        evidence[build] = BuildEvidence(hits=hits, mismatches=mismatches, p_reject=round_sig(p), supported=ok)
        if ok:
            supported.append(build)
    return BuildTest(design=BuildDesign(eps0=th.eps0, alpha=th.alpha_build, n_min=n_min), evidence=evidence, supported=tuple(supported))


test_builds.__test__ = False  # the name starts with test_: keep pytest from collecting it when a test module imports it


@dataclass(frozen=True)
class BuildDecision:
    """How the build question ended. `outcome` is `determined`, `declared_unverified`, `conflict`, `undetermined` or `unsupported`."""

    outcome: str
    report: BuildReport
    detected: Optional[str] = None
    reason: Optional[str] = None  # fixed wording for BUILD_UNDETERMINED (S02 section 5)


def decide_build(test: Optional[BuildTest], *, header_build: Optional[str], declared_build: Optional[str]) -> BuildDecision:
    """S02 section 4.3: determined iff exactly one build is supported and the header does not contradict it; a declared build is a hypothesis.

    `header_build` comes from the `##contig` lengths (None when the header has none), `declared_build` from the researcher. Without a probe panel (`test` is
    None, for example after a hash mismatch) only the declared route is left: verified false and the tier capped at B (S02 section 7).
    """
    evidence = dict(test.evidence) if test else {}
    design = test.design if test else None
    supported = test.supported if test else ()

    def make(**kw: object) -> BuildReport:
        return BuildReport(design=design, evidence=evidence, **kw)  # type: ignore[arg-type]

    claimed = declared_build or header_build
    claimed_from = "declaration" if declared_build else "header contig lengths"
    if len(supported) == 1:
        detected = supported[0]
        contradicting = [
            (source, value) for source, value in (("declaration", declared_build), ("header contig lengths", header_build)) if value and value != detected
        ]
        if contradicting:
            source, value = contradicting[0]
            report = make(
                determined=None, declared=value, declared_from=source, header_agrees=(header_build == detected) if header_build else None, verified=False
            )
            return BuildDecision("conflict", report, detected=detected)
        if detected == "CHM13":
            report = make(determined="CHM13", declared=declared_build, header_agrees=(header_build == detected) if header_build else None, verified=True)
            return BuildDecision("unsupported", report, detected=detected, reason="build CHM13 is not supported")
        report = make(determined=detected, declared=declared_build, header_agrees=(header_build == detected) if header_build else None, verified=True)
        return BuildDecision("determined", report, detected=detected)
    if len(supported) > 1:
        report = make(determined=None, declared=claimed, declared_from=claimed_from if claimed else None, verified=False)
        return BuildDecision("undetermined", report, reason="reference alleles match more than one supported build")
    # no build is supported by the content
    alpha = design.alpha if design else 0.0
    if claimed == "CHM13":
        report = make(determined="CHM13", declared=declared_build, declared_from=None if declared_build else claimed_from, verified=False)
        return BuildDecision("unsupported", report, detected="CHM13", reason="build CHM13 is not supported")
    # S02 section 4.3: only a declared build is a hypothesis. With a probe panel the header can agree or contradict but never stands in for a declaration;
    # it is the fallback only when no panel was usable (`test` is None, section 7).
    if claimed and (declared_build or test is None):
        seen = evidence.get(claimed)
        rejected = seen is not None and seen.hits > 0 and seen.p_reject <= alpha
        if not rejected:
            agrees = None if not header_build else header_build == claimed
            report = make(
                determined=claimed, declared=declared_build, declared_from=None if declared_build else claimed_from, header_agrees=agrees, verified=False
            )
            return BuildDecision("declared_unverified", report)
    n_best = max((e.hits for e in evidence.values()), default=0)
    n_min = design.n_min if design else 0
    if test is not None and n_min > 0 and n_best >= n_min:
        reason = "reference alleles match no supported build (typical of array conversions or flipped strands)"
    else:
        reason = f"too few panel sites matched ({n_best} of at least {n_min})"
    report = make(determined=None, declared=declared_build, declared_from=None if declared_build or not claimed else claimed_from, verified=False)
    return BuildDecision("undetermined", report, reason=reason)


def conflict_counts(evidence: dict[str, BuildEvidence], detected: str, declared: str) -> tuple[int, int, int, int]:
    """`(m, n, m2, n2)` for the BUILD_CONFLICT message: matches and hits for the detected build, then for the declared one."""
    det, dec = evidence[detected], evidence.get(declared, BuildEvidence(hits=0, mismatches=0, p_reject=1.0, supported=False))
    return det.hits - det.mismatches, det.hits, dec.hits - dec.mismatches, dec.hits
