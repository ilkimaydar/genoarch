"""Computational-evidence combiners of S04 sections 4.1 to 4.3: routing, the concordance rule, splice thresholds and the caps.

Every function here is pure. The choices that S04 marks "my pick" are marked again where they are used.
"""

from __future__ import annotations

import math
from typing import Optional

# Consequence terms by route. S04 section 4.1 names the routes in words (missense, synonymous, intronic and splice-region, loss of function, in-frame
# indels, UTR and structural). The Sequence Ontology term names below are the ones S03 and S04 use for `missense_variant`; the others are written from
# the usual VEP vocabulary and were not checked against the VEP documentation (no network): UNVERIFIED.
LOF_TERMS = ("stop_gained", "frameshift_variant", "splice_donor_variant", "splice_acceptor_variant", "start_lost")
INFRAME_TERMS = ("inframe_insertion", "inframe_deletion")
MISSENSE_TERMS = ("missense_variant",)
SPLICE_TERMS = ("splice_region_variant", "synonymous_variant", "intron_variant")
NO_COMPUTATION_TERMS = ("5_prime_UTR_variant", "3_prime_UTR_variant", "transcript_ablation", "transcript_amplification", "structural_variant")
_PRIORITY = LOF_TERMS + INFRAME_TERMS + MISSENSE_TERMS + SPLICE_TERMS + NO_COMPUTATION_TERMS

SPLICE_PP3_AT_LEAST = 0.2  # S04 4.2: SpliceAI 0.2 or more is PP3 (Supporting) [W23]
SPLICE_BP4_AT_MOST = 0.1  # 0.1 or less is BP4 (Supporting)
SPLICE_POINTS = 1
GOF_DN_PP3_CAP = 1  # S04 4.3 (my pick): mechanism GoF or DN caps PP3 at Supporting
PP3_PM1_CAP = 4  # S04 4.2: PP3 plus PM1 is capped at Strong, missense only [PE22]


def route_consequence(consequence: str) -> tuple[str, Optional[str]]:
    """`(route, term)` for a VEP consequence string (several terms joined by `&` are allowed; the first by priority decides).

    Routes: `lof` (PVS1 tree), `inframe` (PM4/BP3 only), `missense` (PP3/BP4), `splice` (splice module), `none` (no computational evidence). A string with no
    known term is `none` with `term` None.
    """
    terms = {t.strip() for t in consequence.split("&")}
    for term in _PRIORITY:
        if term in terms:
            if term in LOF_TERMS:
                return "lof", term
            if term in INFRAME_TERMS:
                return "inframe", term
            if term in MISSENSE_TERMS:
                return "missense", term
            if term in SPLICE_TERMS:
                return "splice", term
            return "none", term
    return "none", None


def concordant_points(primary: int, second: Optional[int]) -> int:
    """A second predictor can only weaken PP3/BP4 evidence (S04 4.2, my pick, test A6).

    Same direction: the smaller magnitude. Opposite direction or an indeterminate second predictor: 0 points. No second predictor, or an indeterminate
    primary: the primary stands.
    """
    if second is None or primary == 0:
        return primary
    if primary * second <= 0:
        return 0
    return int(math.copysign(min(abs(primary), abs(second)), primary))


def splice_points(delta_max: float) -> int:
    """Splice evidence from a SpliceAI-type maximum delta score in [0, 1]: +1 at 0.2 or more, -1 at 0.1 or less, 0 between (S04 4.2 [W23])."""
    if not 0.0 <= delta_max <= 1.0:
        raise ValueError("a delta score lies in [0, 1]")
    if delta_max >= SPLICE_PP3_AT_LEAST:
        return SPLICE_POINTS
    if delta_max <= SPLICE_BP4_AT_MOST:
        return -SPLICE_POINTS
    return 0


def mechanism_cap(points: int, mechanism: str, pp3_cap: Optional[str] = None) -> tuple[int, Optional[str]]:
    """Cap PP3 (positive points only) at Supporting when the gene mechanism is GoF or DN, or when sub-step 4e's `pp3_cap` says so. Returns the points and
    the reason (`mechanism` or `pp3_cap`) when a cap changed them."""
    if points > GOF_DN_PP3_CAP:
        if pp3_cap == "supporting":
            return GOF_DN_PP3_CAP, "pp3_cap"
        if mechanism in ("GoF", "DN"):
            return GOF_DN_PP3_CAP, "mechanism"
    return points, None


def pp3_pm1_cap(pp3: int, pm1: int) -> int:
    """PP3 points after the joint cap: PP3 plus PM1 may not pass 4 points (S04 4.2). Which of the two gives way is not stated (UNVERIFIED); PP3 does, so
    the person's PM1 stays as entered. Only positive points are capped."""
    if pp3 <= 0 or pm1 <= 0:
        return pp3
    return max(0, min(pp3, PP3_PM1_CAP - pm1))
