"""SB5-10: the amendments SB5 asks of S05's `NextEvidence`, built as a wider model beside the shipped one (nothing in `genoarch_reconcile` is edited),
and the A10 stage ids
of 5a, 5b and 6a as a proposal.

Decisions: SB5-D2 (gain is bits under S05's rule, for likelihood items only, with `gain_basis`; a producer's number moves to `source_value` with its
unit), SB5-D3 (5b is the
Step 5 contract), TH21 (IFC04, default option a: one NextEvidence shape, the source list widened, kinds added only by owner decision, an unknown kind raises).

What is widened (SB5 "Conflicts with neighbours", item 1): kinds `functional_assay`, `second_allele_search`, `intake_item`; sources `5a`, `5b`, `6a`,
`S07`, `S16`, `S19`.
S07's own kind words are not added: they need an owner mapping (see `producers`). The fifth trigger (one qualifying allele in a recessive gene, audit
G01-017) is
`wording.TRIGGERS` entry NE5 and is emitted by `genoarch_reconcile.reconcile` when `extended_kinds=True`. The A10 ids are a text for the owner; A10 is
not edited.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Literal, Optional

from genoarch_reconcile import S05Result
from genoarch_reconcile import constants as C
from genoarch_reconcile.models_sb5 import S5bOutput
from genoarch_reconcile.stages import STAGE_IDS
from pydantic import model_validator

from ._base import Id, Short, Strict
from .defaults import DEFAULT_SETTINGS, ExtSettings, assumed_all
from .producers import UnknownKindError

SOURCES_EXT = ("S01", "S03", "S04", "S05", "5a", "5b", "6a", "S07", "S16", "S19")
KINDS_EXT = C.ALL_NEXT_KINDS


class NextEvidenceExt(Strict):
    """Integration shim for the widened S05 `NextEvidence` (SB5 section 5). S05 `NextEvidence` with the SB5 amendments. `gain` is bits under S05's
    rule and only for likelihood items, and then `gain_basis` says which
    bits (UNVERIFIED names);
    a producer's own number, with its unit, is in `source_value` and `gain` is None."""

    kind: Literal[
        "parental_genotypes",
        "segregation",
        "extra_hpo_terms",
        "variant_reclassification",
        "rna_or_sv_analysis",
        "ancestry_matched_frequencies",
        "reanalysis_later",
        "functional_assay",
        "second_allele_search",
        "intake_item",
    ]
    source: Literal["S01", "S03", "S04", "S05", "5a", "5b", "6a", "S07", "S16", "S19"]
    target_ranks: list[int]
    detail: Short
    gain: Optional[float] = None
    gain_basis: Optional[Literal["s05_bits", "bayes_bits"]] = None
    source_value: Optional[dict[str, Any]] = None

    @model_validator(mode="after")
    def _basis_goes_with_gain(self) -> "NextEvidenceExt":
        if (self.gain is None) != (self.gain_basis is None):
            raise ValueError("gain and gain_basis go together")
        if self.gain is not None and self.source_value is not None:
            raise ValueError("a likelihood item has a gain; a producer's own number is in source_value of a rule item only")
        return self


def _source(name: str) -> str:
    if name not in SOURCES_EXT:
        raise UnknownKindError("source")
    return name


def from_5b(out: S5bOutput, settings: ExtSettings = DEFAULT_SETTINGS) -> list[NextEvidenceExt]:
    """The ranked items of a 5b result, in order, then its rule items. Under D2 the gain of a ranked item is `eig_bits_s05` (basis `s05_bits`); the
    setting `bayes_bits` uses the
    belief-level information instead. Items below the noise floor are not offered (5b reports them separately)."""
    items = []
    for r in out.ranked:
        gain = r.eig_bits_bayes if settings.gain_basis == "bayes_bits" else r.eig_bits_s05
        items.append(
            NextEvidenceExt(kind=r.kind, source=_source(r.source), target_ranks=r.target_ranks, detail=r.detail, gain=gain, gain_basis=settings.gain_basis)
        )
    for ri in out.rule_items:
        items.append(NextEvidenceExt(kind=ri.kind, source=_source(ri.source), target_ranks=ri.target_ranks, detail=ri.detail, source_value=ri.source_value))
    return items


def from_s05(result: S05Result) -> list[NextEvidenceExt]:
    """S05's own list in the wider shape. A gain S05 carries comes from a producer in the producer's units (S04's number, SB5 conflicts item 1), so it
    moves to `source_value`
    and `gain` stays empty: S05 bits exist only where 5b computed them."""
    out = []
    for n in result.output.next_evidence:
        value = None if n.gain is None else {"name": "gain", "value": n.gain, "unit": f"{n.source} units, not S05 bits"}
        out.append(NextEvidenceExt(kind=n.kind, source=_source(n.source), target_ranks=n.target_ranks, detail=n.detail, source_value=value))
    return out


# ---------------------------------------------------------------------------------------------------------------- A10 ids
class StageIdProposal(Strict):
    step: Literal["5a", "5b", "6a"]
    stage_id: Id
    placement: Literal["t0_client"]
    abstention_code: Optional[Id]
    a10_reason: Optional[Id]
    reason_basis: Short


def a10_stage_ids() -> list[StageIdProposal]:
    """The ids and reason mappings SB5 asks A10 for (section 7 and Conflicts item 1). 5a, 5b and 6a run in the browser (SB5 section 9). The reason of
    `ANNOTATION_SPARSE` is SB5's own
    pick; that of `NO_ITEM_ABOVE_NOISE` is the pick of `genoarch_reconcile` (the spec does not state it). 6a returns assessments with codes, not a
    stage abstention."""
    return [
        StageIdProposal(
            step="5a",
            stage_id=STAGE_IDS["5a"],
            placement="t0_client",
            abstention_code="ANNOTATION_SPARSE",
            a10_reason="input_out_of_domain",
            reason_basis="SB5 Conflicts item 1 (a pick of the spec's author)",
        ),
        StageIdProposal(
            step="5b",
            stage_id=STAGE_IDS["5b"],
            placement="t0_client",
            abstention_code="NO_ITEM_ABOVE_NOISE",
            a10_reason="no_evidence_found",
            reason_basis="a pick of genoarch_reconcile; SB5 section 5 gives no reason",
        ),
        StageIdProposal(
            step="6a",
            stage_id=STAGE_IDS["6a"],
            placement="t0_client",
            abstention_code=None,
            a10_reason=None,
            reason_basis="6a codes are per-assay results, not a stage abstention (SB5 section 5, 6a)",
        ),
    ]


def amendment_table(settings: ExtSettings = DEFAULT_SETTINGS) -> list[dict[str, Any]]:
    """The five amendments of SB5-10 with their status, for the owner. Every row is a proposal; the shipped S05 contract is unchanged."""
    labels = assumed_all(("SB5-D2", "SB5-D3"), settings)
    rows: Sequence[tuple[str, str]] = (
        ("kinds", "add functional_assay, second_allele_search and intake_item to the closed kind list (TH21: further kinds only by owner decision)"),
        ("sources", "add 5a, 5b, 6a, S07, S16 and S19 to the source list"),
        ("gain_basis", "carry gain_basis beside gain; a producer's own number goes to source_value with its unit"),
        ("fifth_trigger", "one qualifying allele in a recessive gene gives second_allele_search"),
        ("a10_ids", "register stage ids for 5a, 5b and 6a and the two abstention reasons (see a10_stage_ids)"),
    )
    return [{"amendment": name, "text": text, "status": "PROPOSED", "default_assumed": labels} for name, text in rows]


__all__ = ["KINDS_EXT", "NextEvidenceExt", "SOURCES_EXT", "StageIdProposal", "a10_stage_ids", "amendment_table", "from_5b", "from_s05"]
