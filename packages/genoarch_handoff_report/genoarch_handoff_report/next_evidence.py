"""One next-evidence shape (IFC02 adapter AD06; theme TH21, an owner item; rows IF02-022, IF02-053, IF02-111).

S05 has seven kinds and a source list, S07 adds six kinds, power_model and eig_bits and no source, S08 sends a triple (evidence_type, gene,
expected_effect), and SX3
adds `pin_corpus`. The unified record is the S05 shape with the source widened. Kinds are only the registered union below; an unknown kind raises, because
adding
one is an owner decision. The S05 model of `genoarch_reconcile` accepts neither the new sources nor the S07 extras until it is widened (PATCH_NOTES), so
`to_s05_model` refuses what it cannot hold instead of dropping fields.
"""

from __future__ import annotations

from typing import Any, Mapping, get_args

from genoarch_omics.outputs import NextEvidence as S07NextEvidence
from genoarch_reconcile.models_s05 import NextEvidence as S05NextEvidence
from genoarch_reconcile.models_s05 import NextKind
from pydantic import ValidationError

from .codes import HandoffRefusal
from .picks import default_assumed

S05_KINDS: tuple[str, ...] = get_args(NextKind)
S07_KINDS: tuple[str, ...] = get_args(S07NextEvidence.model_fields["kind"].annotation)
SX3_KINDS: tuple[str, ...] = ("pin_corpus",)  # SX3 5c (IF02-111)
KINDS: tuple[str, ...] = S05_KINDS + S07_KINDS + SX3_KINDS
ORIGINS: tuple[str, ...] = ("S01", "S03", "S04", "S05", "5a", "5b", "6a", "S07", "S08", "SX3")  # the first seven are the S05 model's own sources


@default_assumed("TH21")
def unify_next_evidence(item: Mapping[str, Any], origin: str) -> dict[str, Any]:
    """One next-evidence item of any origin as `{kind, source, target_ranks, detail, gain?, power_model?, eig_bits?}`. DEFAULT_ASSUMED TH21.

    An S08 triple (`evidence_type`, `gene`, `expected_effect`) becomes kind, a gene target and a detail text. The source is the item's own when it has one,
    else the
    origin. A kind outside `KINDS` or a source outside `ORIGINS` is refused. Fields the origin does not have are not added.
    """
    if "evidence_type" in item:
        kind, detail, ranks = item["evidence_type"], item.get("expected_effect"), []
        body: dict[str, Any] = {"kind": kind, "target_ranks": ranks, "detail": detail if isinstance(detail, str) else ""}
    else:
        body = {"kind": item.get("kind"), "target_ranks": list(item.get("target_ranks", [])), "detail": item.get("detail", "")}
        for extra in ("gain", "power_model", "eig_bits"):
            if item.get(extra) is not None:
                body[extra] = item[extra]
    if body["kind"] not in KINDS:
        raise HandoffRefusal("HR-NEXT-KIND")
    source = item.get("source", origin)
    if source not in ORIGINS:
        raise HandoffRefusal("HR-NEXT-SOURCE")
    body["source"] = source
    return body


def to_s05_model(item: Mapping[str, Any]) -> S05NextEvidence:
    """The unified item as the `genoarch_reconcile` model, or `HR-NEXT-S05-MODEL` when that model cannot hold it (a source it lacks, an S07 extra)."""
    try:
        return S05NextEvidence.model_validate(dict(item))
    except ValidationError:
        raise HandoffRefusal("HR-NEXT-S05-MODEL") from None


__all__ = ["KINDS", "ORIGINS", "S05_KINDS", "S07_KINDS", "SX3_KINDS", "to_s05_model", "unify_next_evidence"]
