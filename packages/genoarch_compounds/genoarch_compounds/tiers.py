"""Tiers and order (S11 section 4 "Tiers (my pick)"; backlog B9) and the risk-ledger admissibility term (S11 section 5; backlog B11, part).

A tier is a category of evidence, not a score. T1: measured, at least 2 independent documents, direction compatible. T2: the same with one document.
T3: measured, direction unknown. T4: a mechanism-annotated drug without passing potency (unranked context). T5: display-only repurposing evidence (M4, M5).
Order: tier, then maturity (approved first), then `p_repro`. This build has no `p_repro` (calibration needs ChEMBL release archives), so the order falls back to
the noise-floor baseline `p_noise`, as the reference script does, and then to the compound id so that the order never depends on the input order.
"""

from typing import Optional

from .models import CompoundRow

FINITE_SAMPLE_B = 1.0  # S11 section 5: B/(n+1) is 0.0099 at n = 100, which gives B = 1 (the loss is a proportion in [0, 1])
GUARANTEE_MIN_TARGETS = 100  # S11 section 5: `guarantee: none` under 100 calibration targets


def tier_for(direction_match: str, n_independent_documents: int) -> str:
    """The tier of a measured compound: unknown direction is T3; compatible is T1 with at least two documents and T2 with one. An opposed compound has
    no tier (it is excluded, never ranked)."""
    if direction_match == "opposed":
        raise ValueError("an opposed compound has no tier")
    if direction_match == "unknown":
        return "T3"
    return "T1" if n_independent_documents >= 2 else "T2"


def order_key(row: CompoundRow) -> tuple:
    """Sort key: tier, approved or later phase first, higher baseline first, then the compound id."""
    phase = row.maturity.max_phase if row.maturity.max_phase is not None else 0
    p = row.activity.p_noise if (row.activity is not None and row.activity.p_noise is not None) else 0.0
    if row.activity is not None and row.activity.p_repro is not None:
        p = row.activity.p_repro
    return (row.tier or "T9", -phase, -p, row.compound.parent_chembl)


def finite_sample_term(n_calibration_targets: int, b: float = FINITE_SAMPLE_B) -> Optional[float]:
    """The smallest certifiable alpha of the conformal-risk-control form, B/(n+1) (S11 section 5, after Angelopoulos22). None when n is 0."""
    if n_calibration_targets < 0:
        raise ValueError("n must not be negative")
    if n_calibration_targets == 0:
        return None
    return b / (n_calibration_targets + 1)


def guarantee_for(n_calibration_targets: int) -> str:
    """`none` under 100 calibration targets, else `stratum` (S11 section 5). With no fitted floor in this build the caller still reports `none`."""
    return "stratum" if n_calibration_targets >= GUARANTEE_MIN_TARGETS else "none"
