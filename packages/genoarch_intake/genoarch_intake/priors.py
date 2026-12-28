"""Prior-variant flags with their grounds, and the order in which reported variants are re-interpreted (task IMP17, S19 backlog task 5, first half).

The flags and the priority come from the rule table (`data/s19_rules.yaml`, section `prior_variants`) and are already in the triage result
(`TriageResult.prior_variants`). This module adds what a reader needs beside them: a plain statement of why each flag exists (new wording of S19
section 4.3, with the S19 source keys in brackets) and a fixed order in which to re-interpret the reported variants.

The order is a pick of this package (UNVERIFIED, owner decision D-S19-6 covers thresholds and mappings of this kind): priority first (HIGH, MEDIUM,
LOW), then more flags before fewer, then the reported class (uncertain significance, likely pathogenic, pathogenic, not provided, likely benign,
benign: S19 says uncertain and likely pathogenic come before benign [DE19]), then the variant id. It ranks work; it says nothing about any variant.
"""
from __future__ import annotations

from collections.abc import Sequence
from typing import Literal, Optional

from genoarch_schema.intake import Priority, PriorVariantRow

from ._models import StrictModel
from .table import RuleTable, default_table

FLAG_WHY: dict[str, str] = {
    "REPORTED_AT_OR_BEFORE_ACMG_2015": (
        "The report is from the year of the ACMG/AMP standards (the configured year) or earlier, so the class may predate current standards [DE19, RI15]."
    ),
    "SINGLE_HET_IN_RECESSIVE_GENE": (
        "One heterozygous variant is listed in a gene reported as recessive, so a second variant may have been missed [AT22]."
    ),
    "LAB_PHENOTYPE_MISFIT": (
        "The laboratory noted that the phenotype fits poorly; some overlooked diagnoses were first set aside for a perceived mismatch [SP26, UDL-01114]."
    ),
}
PRIORITY_WHY: dict[str, str] = {
    "HIGH": "Uncertain significance, likely pathogenic or pathogenic, with at least one flag.",
    "MEDIUM": "Neither a benign class nor a flagged one.",
    "LOW": "A benign or likely benign class.",
}
CLASS_ORDER: tuple[str, ...] = (
    "UNCERTAIN_SIGNIFICANCE", "LIKELY_PATHOGENIC", "PATHOGENIC", "NOT_PROVIDED", "LIKELY_BENIGN", "BENIGN",
)
PRIORITY_ORDER: tuple[str, ...] = ("HIGH", "MEDIUM", "LOW")
ReportedClass = Literal["PATHOGENIC", "LIKELY_PATHOGENIC", "UNCERTAIN_SIGNIFICANCE", "LIKELY_BENIGN", "BENIGN", "NOT_PROVIDED"]


class ReinterpretationRow(StrictModel):
    """One reported variant in re-interpretation order. `why` lists the grounds of its flags and, last, of its priority."""

    rank: int
    variant_id: str
    test_id: str
    gene: Optional[str]
    reported_class: ReportedClass
    priority: Priority
    flags: list[str]
    why: list[str]


def flag_grounds_cover_table(table: Optional[RuleTable] = None) -> bool:
    """True when `FLAG_WHY` has exactly the flags of the rule table (the check a test and a loader can run)."""
    active = table or default_table()
    return set(FLAG_WHY) == {flag.flag for flag in active.prior_variants.flags}


def _sort_key(row: PriorVariantRow) -> tuple[int, int, int, str]:
    return (PRIORITY_ORDER.index(row.priority), -len(row.flags), CLASS_ORDER.index(row.reported_class), row.variant_id)


def plan_prior_variants(rows: Sequence[PriorVariantRow]) -> list[ReinterpretationRow]:
    """The reported variants of a triage result in re-interpretation order, with the grounds of each flag. Pure and deterministic."""
    ordered = sorted(rows, key=_sort_key)
    return [
        ReinterpretationRow(
            rank=position, variant_id=row.variant_id, test_id=row.test_id, gene=row.gene, reported_class=row.reported_class,  # type: ignore[arg-type]
            priority=row.priority, flags=list(row.flags), why=[FLAG_WHY[flag] for flag in row.flags] + [PRIORITY_WHY[row.priority]],
        )
        for position, row in enumerate(ordered, start=1)
    ]


__all__ = [
    "CLASS_ORDER", "FLAG_WHY", "PRIORITY_ORDER", "PRIORITY_WHY", "ReinterpretationRow", "flag_grounds_cover_table", "plan_prior_variants",
]
