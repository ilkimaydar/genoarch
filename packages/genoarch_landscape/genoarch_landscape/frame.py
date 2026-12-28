"""Frame classifier of node 2 (task B10, spec 4.8): group definition, the count rules and the local join against a gene-level list.

S09's modality table sets the group: an allele-selective modality gives `variant` (independent reported observations of the exact variant, ClinVar records as a
proxy), anything else gives `mechanism_group` (distinct pathogenic or likely pathogenic variants with the same predicted consequence). Up to 2 is
`individualized`,
3 to 9 `cluster`, 10 or more `broader`. The cut-off 9 is a pick of the spec's author (D-S21-7). The labels describe how many reported observations exist in the
sources searched; they are lower bounds and not a statement about any person or any approach.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Sequence

from .vocab import CLUSTER_MAX, FRAME_RULES, INDIVIDUALIZED_MAX

ALLELE_SELECTIVE = "allele_selective_reduction"  # the S09 modality name that s21_rules.group_definition reads (name UNVERIFIED against S09)
PATHOGENIC_CLASSES = (
    "pathogenic",
    "likely_pathogenic",
)  # spec 4.8: "pathogenic or likely pathogenic" (the value spelling is the fixture's, UNVERIFIED for ClinVar)


def group_definition(modalities_supported: Sequence[str]) -> Optional[str]:
    """None when S09 supports no modality; `variant` when an allele-selective one is supported; otherwise `mechanism_group`."""
    if not modalities_supported:
        return None
    return "variant" if ALLELE_SELECTIVE in modalities_supported else "mechanism_group"


def classify(group_def: Optional[str], n_variant_observations: Optional[int], n_group_variants: Optional[int]) -> tuple[str, str, str]:
    """(label, rule id, basis). No definition or no count gives `not_assessable`; zero in a variant group is `absence_in_scope`, never "none exist"."""
    count = {"variant": n_variant_observations, "mechanism_group": n_group_variants}.get(group_def or "")
    if group_def is None or count is None:
        return "not_assessable", FRAME_RULES["not_assessable"], "no_count"
    if count <= INDIVIDUALIZED_MAX:
        return "individualized", FRAME_RULES["individualized"], ("absence_in_scope" if count == 0 else "observed_count")
    if count <= CLUSTER_MAX:
        return "cluster", FRAME_RULES["cluster"], "observed_count"
    return "broader", FRAME_RULES["broader"], "observed_count"


@dataclass(frozen=True)
class GeneListRow:
    """One reported observation in a gene-level list. The list is fetched by gene symbol only and joined here, so no variant leaves the platform (G02-062)."""

    record_id: str
    variant_id: str
    consequence: str
    classification: str


@dataclass(frozen=True)
class JoinResult:
    """Counts from the local join of one case variant against a gene-level list; both are lower bounds."""

    n_variant_observations: int
    n_group_variants: int


def join_gene_list(rows: Sequence[GeneListRow], variant_id: str, consequence: str) -> JoinResult:
    """Count records of the exact variant, and distinct pathogenic or likely pathogenic variants with the same consequence.

    The exact-variant count does not filter on classification, because the spec states the filter only for the mechanism group (UNVERIFIED reading).
    """
    exact = sum(1 for row in rows if row.variant_id == variant_id)
    group = {row.variant_id for row in rows if row.consequence == consequence and row.classification in PATHOGENIC_CLASSES}
    return JoinResult(exact, len(group))
