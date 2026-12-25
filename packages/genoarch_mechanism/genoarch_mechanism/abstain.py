"""Abstention messages and resolvers (S06 section 5 table; backlog task 11).

The message texts are the section 5 table's own wording with its placeholders filled. `resolves_with` actions for TISSUE_NOT_COVERED and
FAMILY_COVERAGE_LOW follow the worked example (S06_examples/S06_worked_example.synthetic.json); the others follow the table's "Resolved by" column.
Expected gain per family would order the INCONCLUSIVE resolvers, but section 5 says it is not yet measured, so they are listed in family order (UNVERIFIED).
The wording has had no clinician review (backlog task 11 flag): an owner step. No message gives a clinical statement.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Optional

from .constants import FAMILIES, MIN_STRATUM_N
from .models import AbstentionOut, ResolveStep

_NUMBER_WORDS = {1: "one", 2: "two", 3: "three", 4: "four"}

MODULE_KIND = {
    "spliceai": "splice predictor",
    "pangolin": "splice predictor",
    "splicevault": "splice predictor",
    "alphagenome": "sequence-to-function model",
    "borzoi": "sequence-to-function model",
}
"""What each gated module is, in plain words, for the LICENCE_GATE and FAMILY_COVERAGE_LOW resolvers."""

A10_REASON = {
    "TISSUE_NOT_COVERED": "input_out_of_domain",
    "FAMILY_COVERAGE_LOW": "no_evidence_found",
    "INCONCLUSIVE": "below_threshold",
    "IMPLAUSIBLE_WITHHELD": "below_threshold",
}
"""Which A10 abstention reason (genoarch_schema.AbstentionReason) each S06 code is closest to. My pick, UNVERIFIED: section 5 names no A10 reason.
LICENCE_GATE is not here: it explains a module, not a stage outcome."""


def format_lr(llr: float) -> str:
    """A likelihood ratio from an LLR for message text: two decimals from 0.01 up, two significant digits below, whole numbers from 100."""
    value = math.exp(llr)
    if value >= 100:
        return f"{value:.0f}"
    if value >= 0.01:
        return f"{value:.2f}"
    return f"{value:.1e}"


def stage_word(stage: str) -> str:
    """`neonatal_onset` becomes `neonatal` (the table says 'at the {stage} stage')."""
    return stage[: -len("_onset")] if stage.endswith("_onset") else stage.replace("_", " ")


def tissue_not_covered(gene: str, tissues: Sequence[str], cell_types: Sequence[str], stage: str) -> AbstentionOut:
    """TISSUE_NOT_COVERED: the affected set is empty, unmappable or measured by no expression resource (section 5)."""
    named = [*tissues, *cell_types]
    label = ", ".join(named) if named else "none could be mapped"
    message = (
        f"Mechanism could not be assessed for {gene}: the tissues and cell types implied by this phenotype ({label}) are not measured in any expression "
        f"resource consulted at the {stage_word(stage)} stage. Missing expression data is not evidence against a mechanism, so no expression-based support "
        "or contradiction was counted."
    )
    steps = (
        ResolveStep(action="name the affected tissue or cell type yourself (tissue_override)"),
        ResolveStep(action="add a single-cell or fetal dataset of the affected tissue"),
        ResolveStep(action="RNA-seq from a clinically accessible tissue of the patient"),
    )
    return AbstentionOut(code="TISSUE_NOT_COVERED", message=message, resolves_with=steps)


def family_coverage_low(gene: str, available: Sequence[str], missing: dict[str, Optional[str]], min_families: int) -> AbstentionOut:
    """FAMILY_COVERAGE_LOW: fewer than `min_families` families have data. `missing` maps each family without data to the kind of blocked module that
    would have supplied it (or None when nothing was blocked), which picks the resolver."""
    word = _NUMBER_WORDS.get(min_families, str(min_families))
    have = ", ".join(available) if available else "none"
    message = f"Fewer than {word} independent evidence families have data for {gene}, so no verdict was issued. Available: {have}."
    steps: list[ResolveStep] = []
    for family in FAMILIES:
        if family not in missing:
            continue
        kind = missing[family]
        if kind is not None:
            steps.append(ResolveStep(action=f"enable a {kind} whose licence permits this deployment (owner decision)"))
        if family == "expression":
            steps.append(ResolveStep(action="RNA-seq from a clinically accessible tissue of the patient"))
        elif kind is None:
            steps.append(ResolveStep(action=f"supply data for the {family} family from a permitted module"))
    return AbstentionOut(code="FAMILY_COVERAGE_LOW", message=message, resolves_with=tuple(steps))


def inconclusive(gene: str, llr_lo: float, llr_hi: float, missing_families: Sequence[str]) -> AbstentionOut:
    """INCONCLUSIVE: the interval spans both thresholds, or the evidence sits between them (section 5; the second case is this package's reading)."""
    message = f"The evidence for {gene} neither supports nor contradicts a mechanism (likelihood ratio {format_lr(llr_lo)} to {format_lr(llr_hi)})."
    steps = tuple(ResolveStep(action=f"add evidence from the {family} family") for family in missing_families)
    return AbstentionOut(code="INCONCLUSIVE", message=message, resolves_with=steps)


def implausible_withheld(gene: str, llr: float, n_cal: int, stratum: str, minimum: int = MIN_STRATUM_N) -> AbstentionOut:
    """IMPLAUSIBLE_WITHHELD: the LLR is low but the stratum has fewer than `minimum` calibration cases (section 5)."""
    message = (
        f"The evidence for {gene} points against a mechanism (likelihood ratio {format_lr(llr)}), but this stratum has {n_cal} calibration cases and an "
        f"implausible verdict needs {minimum} to carry an error guarantee. The evidence is shown, not counted."
    )
    steps = (ResolveStep(action=f"more solved cases in stratum {stratum}", quantity=max(minimum - n_cal, 1)),)
    return AbstentionOut(code="IMPLAUSIBLE_WITHHELD", message=message, resolves_with=steps)


def licence_gate(module: str) -> AbstentionOut:
    """LICENCE_GATE: a module the operator profile or the terms do not allow was not run (section 5)."""
    message = f"{module} was not run because its licence does not allow this deployment; the verdict was computed without it."
    steps = (
        ResolveStep(action=f"owner decision on the operator profile and the licence of {module} (S06-D1)"),
        ResolveStep(action="use a permitted alternative module"),
    )
    return AbstentionOut(code="LICENCE_GATE", message=message, resolves_with=steps)
