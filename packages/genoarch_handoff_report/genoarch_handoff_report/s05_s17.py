"""S05 to S17 hand-off: the S05 output as a report envelope (IFC02 adapters AD04, AD05, AD06, AD09, AD13; themes TH01, TH04, TH11, TH21, TH23; rows
IF02-013, IF02-029, IF02-031, IF02-053, IF02-061).

The report reads hypotheses with a disease id, canonical variant keys, a posterior number, `prov_event:N` evidence ids, the gate, the next-evidence list and the
risk ledger. The adapter derives the status from the gate (answered gives SUCCEEDED, otherwise ABSTAINED), keeps every variant as a canonical key (a bare
`M-` key of S05 becomes `MT-`), refuses a gate with no threshold instead of inventing one, and never fills a missing disease id.
"""

from __future__ import annotations

from typing import Any, Optional, Sequence

from genoarch_reconcile.models_s05 import S05Output

from .codes import HandoffRefusal
from .disease import disease_fields
from .envelope import make_envelope
from .ids import variant_id_to_key
from .next_evidence import unify_next_evidence
from .picks import DEFAULT_PICKS, Picks, default_assumed
from .provenance import prov_seq, prov_seqs
from .status import cascade_from_gate


def _gate_dict(gate: Any) -> dict[str, Any]:
    body = gate.model_dump(mode="json")
    if body.get("threshold") is None:
        raise HandoffRefusal("HR-GATE-FORM")
    if body["answered"] and body["confidence"] < body["threshold"]:
        raise HandoffRefusal("HR-GATE-CONTRADICTS")  # VER14 F09: IMP30 does not refuse this gate; the adapter does
    return body


@default_assumed("TH01", "TH04", "TH11", "TH21")
def s05_envelope(
    output: S05Output,
    *,
    pins: Sequence[int] = (),
    prov_events: Optional[Sequence[Any]] = None,
    picks: Picks = DEFAULT_PICKS,
    consumer_accepts_none: Optional[bool] = None,
) -> dict[str, Any]:
    """The report envelope of an S05 output. DEFAULT_ASSUMED TH01, TH04, TH11, TH21.

    `prov_events` defaults to the union of the evidence ids of the hypotheses. The report's own hash seals the envelope (`make_envelope`).
    """
    hypotheses = []
    for hypothesis in sorted(output.hypotheses, key=lambda h: h.rank):
        if hypothesis.gene_symbol is None:
            raise HandoffRefusal("HR-ID-FORM")
        hypotheses.append(
            {
                "rank": hypothesis.rank,
                **disease_fields(hypothesis.disease_id, picks, consumer_accepts_none=consumer_accepts_none),
                "gene_symbol": hypothesis.gene_symbol,
                "variants": [variant_id_to_key(v) for v in hypothesis.variants],
                "posterior": hypothesis.posterior,
                "evidence_ids": [f"prov_event:{seq}" for seq in prov_seqs(hypothesis.evidence_ids)],
            }
        )
    cascade = cascade_from_gate(output.gate)
    seqs = prov_seqs([prov_seq(ref) for h in output.hypotheses for ref in h.evidence_ids]) if prov_events is None else prov_seqs(list(prov_events))
    payload = {
        "mode": output.mode,
        "hypotheses": hypotheses,
        "nota_mass": output.nota_mass,
        "gate": _gate_dict(output.gate),
        "next_evidence": [unify_next_evidence(item.model_dump(mode="json", exclude_none=True), "S05") for item in output.next_evidence],
        "carry_forward": list(output.carry_forward),
    }
    return make_envelope(
        "S05",
        "SUCCEEDED" if cascade == "ANSWERED" else "ABSTAINED",
        payload,
        risk_ledger={**output.risk_ledger, "stage": "S05"},
        pins=pins,
        prov_events=seqs,
        model_version=output.model_version,
    )


__all__ = ["s05_envelope"]
