"""SB5-07: producer adapters for 5b. Each turns what one producer offers into `Candidate` rows that `genoarch_reconcile.rank_candidates` ranks.

Built under decisions SB5-D2 (the gain currency: a producer's own number travels in `source_value` with its unit, never as S05 bits) and TH21 (IFC04,
default option a:
one NextEvidence shape, kinds added only by owner decision, the adapter raises for a kind it does not know). IMP27 already adapts S01 `next_phenotypes` and S04
`vus_resolution` (`genoarch_reconcile.adapters`); this module adds S07 (`eig_bits`), S16 (`next_best_tests`), S19 (`intake_item`), the `resolves_with`
lists of S03 and S06,
and the shim for the S01 export that SB5-07 asks S01 for.

A producer's kind word that is not in the closed list of 5b raises `UnknownKindError` unless the caller passes a `kind_map` (an owner decision).
`PROPOSED_S07_KIND_MAP` is
this package's proposal for the three RNA words of S07 (UNVERIFIED: S07's own text for them was not re-read); the other three S07 words have no proposal.

Cost classes are ordinal (SB5 section 4, 5b item 4). The class of each producer item below is this package's pick from those definitions (UNVERIFIED).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Optional, get_args

from genoarch_pedigree.shims import s05_next_evidence
from genoarch_reconcile.models_sb5 import Candidate, CostClass, Kind5b, Likelihood
from genoarch_schema.intake import TriageRequest

from ._base import Id, Prob, Short, Strict, safe_id

KINDS_5B = frozenset(get_args(Kind5b))
S07_COST = {"alternative_tissue_rna": "C4", "deeper_rna_coverage": "C3", "nmd_inhibited_rna": "C4"}  # UNVERIFIED picks (new sample, new omics)
PROPOSED_S07_KIND_MAP = {
    "alternative_tissue_rna": "rna_or_sv_analysis",
    "deeper_rna_coverage": "rna_or_sv_analysis",
    "nmd_inhibited_rna": "rna_or_sv_analysis",
}  # UNVERIFIED


class UnknownKindError(ValueError):
    """A producer's kind word has no place in the closed 5b list and the caller gave no mapping for it (TH21: kinds are added by the owner, not guessed)."""

    def __init__(self, producer: str) -> None:
        super().__init__(f"{producer}: a kind word is not in the closed list and has no owner mapping")
        self.producer = producer


def _kind(word: str, producer: str, kind_map: Optional[Mapping[str, str]]) -> str:
    kind = (kind_map or {}).get(word, word)
    if kind not in KINDS_5B:
        raise UnknownKindError(producer)
    return kind


def candidates_from_s07(items: Sequence[Any], *, kind_map: Optional[Mapping[str, str]] = None, target_ranks_default: Sequence[int] = (1,)) -> list[Candidate]:
    """Rule items from S07's `NextEvidence` rows (kind, target_ranks, detail, power_model, eig_bits). S07's `eig_bits` is bits under S07's own model,
    so it is passed through
    with that unit and never read as S05's gain. Any row whose kind word is unmapped raises; so does a row whose mapped kind has no cost class here."""
    out = []
    for i, item in enumerate(items):
        word = item.kind
        kind = _kind(word, "S07", kind_map)
        if word not in S07_COST:
            raise UnknownKindError("S07")
        value = None
        if item.eig_bits is not None:
            value = {"name": "eig_bits", "value": item.eig_bits, "unit": "S07 bits under S07's own model, not S05's rule", "power_model": item.power_model}
        out.append(
            Candidate(
                id=f"s07-{i}",
                kind=kind,
                source="S07",
                cost_class=S07_COST[word],
                target_ranks=list(item.target_ranks) or list(target_ranks_default),
                detail=f"S07 evidence word {safe_id(word)} (a new RNA-level test of the candidate mechanism).",
                source_value=value,
            )
        )
    return out


def candidates_from_s16(output: Mapping[str, Any], parents: Optional[set[str]] = None, target_ranks: Sequence[int] = (1,)) -> list[Candidate]:
    """Rule items from an S16 output (`next_best_tests`, or the `resolves_with` of its abstention), through the S16 package's own mapping (`s05_next_evidence`):
    `parental_genotypes` for a parent of the proband, otherwise `segregation`. The gain is `expected_log10_bf_gain` in S16's units, never bits."""
    rows = s05_next_evidence(output, parents)
    return [
        Candidate(
            id=f"s16-{i}",
            kind=r.kind,
            source="S16",
            cost_class="C2",
            target_ranks=list(target_ranks),
            detail=f"S16 relative test ({safe_id(r.detail.split()[-1])}).",
            source_value=None if r.gain is None else {"name": "expected_log10_bf_gain", "value": r.gain, "unit": "S16 log10 Bayes-factor units, not bits"},
        )
        for i, r in enumerate(rows)
    ]


def candidates_from_s19(requests: Sequence[TriageRequest], target_ranks: Sequence[int] = (1,)) -> list[Candidate]:
    """Rule items from S19 triage requests (`kind` is `intake_item`, a record or field task: class C0). S19 carries no calibrated gain in v0, so there
    is no number to
    pass through; the request's free `effect` text is not echoed."""
    return [
        Candidate(
            id=f"s19-{i}",
            kind="intake_item",
            source="S19",
            cost_class="C0",
            target_ranks=list(target_ranks),
            detail=f"S19 intake item {safe_id(r.item_code)} (rule {safe_id(r.rule)}, priority {safe_id(str(r.priority))}).",
            source_value=None if r.gain is None else {"name": "gain", "value": r.gain, "unit": "S19 gain, unit not stated"},
        )
        for i, r in enumerate(requests)
    ]


def candidates_from_resolves_with(
    actions: Sequence[str], *, source: str, kind_map: Mapping[str, str], cost_class: CostClass = "C1", target_ranks: Sequence[int] = (1,)
) -> list[Candidate]:
    """Rule items from the `resolves_with` actions of an S03 or S06 abstention or flag. The action words are the producer's; `kind_map` (an owner
    decision) says which closed kind
    each stands for, and an action with no entry raises `UnknownKindError`. Cost class is the caller's (default C1, computation or re-examination of
    data held)."""
    return [
        Candidate(
            id=f"{source.lower()}-{i}",
            kind=_kind(a, source, kind_map),
            source=source,
            cost_class=cost_class,
            target_ranks=list(target_ranks),
            detail=f"{source} resolving action {safe_id(a)}.",
        )
        for i, a in enumerate(actions)
    ]


# ---------------------------------------------------------------------------------------------------------------- the S01 export (integration shim)
class S01EigItem(Strict):
    """One test S01 would export with its outcome table over S05's hypotheses (integration shim named after the upstream stage; no such export exists in
    `genoarch_phenotyping`, and SB5-07 asks S01 for it). `p[o][j]`: P(outcome o | hypothesis j), columns in rank order then NOTA, as in `Likelihood`."""

    id: Id
    outcomes: list[Short]
    p: list[list[Prob]]
    n_eff: int
    detail: Short
    target_ranks: list[int]


class S01EigExport(Strict):
    items: list[S01EigItem]


def candidates_from_s01_export(export: S01EigExport) -> list[Candidate]:
    """Likelihood items (kind `extra_hpo_terms`, class C1) from the S01 export: these are the items whose gain 5b computes in S05 bits, because S01
    supplies the table."""
    return [
        Candidate(
            id=f"s01-eig-{it.id}",
            kind="extra_hpo_terms",
            source="S01",
            cost_class="C1",
            target_ranks=list(it.target_ranks),
            detail=it.detail,
            likelihood=Likelihood(outcomes=list(it.outcomes), p=[list(row) for row in it.p], n_eff=it.n_eff),
        )
        for it in export.items
    ]


S01_EXPORT_REQUEST = (
    "Request to the S01 owner (SB5-07): export, for every candidate next phenotype, the outcome table P(outcome | hypothesis) over the S05 "
    "hypotheses in rank order followed "
    "by the none-of-the-above column, with the number of observations behind each column (n_eff). Without it 5b can only pass S01's own gain "
    "through as a rule item."
)

__all__ = [
    "KINDS_5B",
    "PROPOSED_S07_KIND_MAP",
    "S01EigExport",
    "S01EigItem",
    "S01_EXPORT_REQUEST",
    "S07_COST",
    "UnknownKindError",
    "candidates_from_resolves_with",
    "candidates_from_s01_export",
    "candidates_from_s07",
    "candidates_from_s16",
    "candidates_from_s19",
]
