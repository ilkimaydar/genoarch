"""One refusal type for every adapter: a closed code, a short detail, the IFC03 rows it answers and the evidence that would resolve it.

An adapter that cannot convert without guessing raises `HandoffRefused`. The refusal converts to a `genoarch_schema.Abstention` (reason word
from A10) so a caller can hand it to the runner; it never becomes a positive result and never reads as "nothing found".
"""

from __future__ import annotations

from typing import Optional

from genoarch_schema import Abstention, AbstentionReason, ResolveWith
from pydantic import BaseModel, ConfigDict, Field

# code -> (A10 AbstentionReason word, one-line meaning). The reason words are this package's own pick (UNVERIFIED against any spec table).
REFUSAL_CODES: dict[str, tuple[str, str]] = {
    "HO_GENE_UNMAPPED": ("ambiguous_mapping", "no gene identity block can be built from the lookup tables passed in"),
    "HO_UNIPROT_MISSING": ("ambiguous_mapping", "the structure step needs a UniProt id and the lookup tables hold none for this gene"),
    "HO_DISEASE_ABSENT": ("input_out_of_domain", "the hypothesis carries no disease id and an adapter never invents one"),
    "HO_DISEASE_OUT_OF_DOMAIN": ("input_out_of_domain", "the disease id prefix is not one the receiving stage accepts"),
    "HO_VARIANT_ANNOTATION_MISSING": ("no_evidence_found", "a listed variant has no consequence in the annotation table passed in"),
    "HO_S05_WITHHELD": ("below_threshold", "the S05 gate withheld its answer and the settings say to refuse"),
    "HO_UPSTREAM_ABSTAINED": ("upstream_abstained", "the S09 object is an abstention or has no usable direction"),
    "HO_MOI_AMBIGUOUS": ("ambiguous_mapping", "several modes of inheritance for one gene and the settings say to refuse"),
    "HO_CLASS_D_ROW": ("input_out_of_domain", "a class D row may not reach the receiving stage"),
    "HO_ENVELOPE_MISSING": ("no_evidence_found", "a stage other than S12 or S13 has no envelope; only the two unbuilt stages are stubbed"),
    "HO_PENDING_OWNER_DECISION": ("input_out_of_domain", "the row needs an owner decision that is not recorded; no code guesses it"),
    "HO_BAD_SHAPE": ("input_out_of_domain", "the object does not have the shape the receiving stage reads"),
}


class Refusal(BaseModel):
    """What an adapter refused and why. `rows` are IFC03 contract-table row ids (for example IFC03-L043)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    code: str
    detail: str = Field(min_length=1, max_length=300)
    rows: tuple[str, ...] = ()
    resolves_with: tuple[str, ...] = ()
    stage_code: Optional[str] = None  # the code the receiving stage would use (for example S09 AMBIGUOUS_GENE_MAPPING), when its spec names one

    def to_abstention(self) -> Abstention:
        """The refusal as a `genoarch_schema.Abstention`; `resolves_with` actions are tokens."""
        reason = REFUSAL_CODES[self.code][0]
        return Abstention(
            reason=AbstentionReason(reason),
            detail=self.detail,
            code=self.stage_code or self.code,
            resolves_with=[ResolveWith(action=action) for action in self.resolves_with],
        )


class HandoffRefused(Exception):
    """Raised by an adapter that would otherwise have to guess; `refusal` holds the typed record."""

    def __init__(self, refusal: Refusal) -> None:
        super().__init__(f"{refusal.code}: {refusal.detail}")
        self.refusal = refusal


def refuse(code: str, detail: str, *, rows: tuple[str, ...] = (), resolves_with: tuple[str, ...] = (), stage_code: Optional[str] = None) -> HandoffRefused:
    """Build the exception for a closed code (an unknown code is a programming error and raises a KeyError of fixed text that does not repeat the code)."""
    if code not in REFUSAL_CODES:
        raise KeyError("unknown refusal code")
    return HandoffRefused(Refusal(code=code, detail=detail[:300], rows=rows, resolves_with=resolves_with, stage_code=stage_code))
