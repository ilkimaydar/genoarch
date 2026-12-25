"""Step 9d: the gene-disease validity gate (SB9 sections 2 and 4; backlog SB9-18).

9d reads the 4c resolver output only (one GenCC pin per run, no second read). Mapping (SB3-D4): OK passes; UNKNOWN and UNGRADED pass with a notice;
CONFLICT and LIMITED_OR_BELOW hold; a refused as-of date is not_replayable and never passes. Only the target pair counts. Tier, date and panel are separate
fields, a CONFLICT shows no single tier, and there is no merged score. A hold is the only way a sub-step changes S09's decision, and only to abstain (I4).
The Open Targets cross-check raises S09D-SOURCE_DISAGREE and never changes the gate. A hold is not a verdict on the disease; it says curators
disagree or rate the
pair below the level this platform needs.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Sequence

from .models import S4cAssertion, S4cOutput, S4cPair
from .s9a_sensitivity import find_gene
from .vocab import GATE

# my pick (UNVERIFIED against SB3): the three lowest ClinGen classes share one rank, because the spec fixes no order among them
TIER_RANK = {"Definitive": 0, "Strong": 1, "Moderate": 2, "Limited": 3, "Disputed": 4, "Refuted": 4, "No Known Disease Relationship": 4}


def gate_of(state: str, asof: str) -> str:
    """not_replayable for a refused as-of date, otherwise the state map."""
    return "not_replayable" if asof == "refused" else GATE[state]


@dataclass
class GateResult:
    block: dict[str, Any]
    code: str | None = None  # abstention code when the gate holds or is not replayable
    fields: dict[str, Any] = field(default_factory=dict)  # message fields for the abstention text


def _assertions(pair: S4cPair) -> list[dict[str, Any]]:
    return [{"panel": a.submitter, "tier": a.term, "curated_on": a.evaluated} for a in pair.assertions]


def _lowest(assertions: Sequence[S4cAssertion]) -> S4cAssertion | None:
    ranked = [(TIER_RANK[a.term], i, a) for i, a in enumerate(assertions) if a.term in TIER_RANK]
    return min(ranked, key=lambda r: (r[0] * -1, r[1]))[2] if ranked else (assertions[0] if assertions else None)


def build_validity_gate(*, s4c: S4cOutput | None, gene_ids: Sequence[str | None], disease_id: str, asof_mode: str = "exact", as_of: str) -> GateResult:
    """The `validity_gate` block and, for a hold or a refusal, the abstention code and the fields of its message."""
    if s4c is None:  # 4c unreadable: never pass (SB9 section 7)
        return GateResult(
            {
                "source": "4c",
                "pin": None,
                "gate": "not_replayable",
                "pairs": [],
                "ot_check": {"compared": False, "agrees": None},
                "flags": ["S09D-NOT_REPLAYABLE"],
            },
            "S09D-NOT_REPLAYABLE",
            {"date": as_of},
        )
    record = find_gene(s4c, gene_ids)
    pair = next((p for p in (record.pairs if record else []) if p.disease_mondo == disease_id), None)
    if pair is None:
        pair = S4cPair(disease_mondo=disease_id, moi=None, assertions=[], headline=None, state="UNKNOWN", asof="exact")
    asof = "refused" if asof_mode == "refused" else pair.asof
    gate = gate_of(pair.state, asof)
    pin = s4c.resources.gencc.pin if s4c.resources.gencc else None
    flags: list[str] = []
    if asof == "refused":
        flags.append("S09D-NOT_REPLAYABLE")
    elif pair.state == "UNKNOWN":
        flags.append("S09D-NOTICE_UNCURATED")
    elif pair.state == "UNGRADED":
        flags.append("S09D-NOTICE_UNGRADED")
    ot_check: dict[str, Any] = {"compared": False, "agrees": None}
    if asof != "refused" and pair.state != "CONFLICT" and pair.headline is not None:
        row = next((s4c.open_targets_rows[f"{g}|{disease_id}"] for g in gene_ids if g and f"{g}|{disease_id}" in s4c.open_targets_rows), None)
        if row is not None and row.tier is not None:
            ot_check = {"compared": True, "agrees": row.tier == pair.headline}
            if not ot_check["agrees"]:
                flags.append("S09D-SOURCE_DISAGREE")
    block = {
        "source": "4c",
        "pin": pin,
        "gate": gate,
        "pairs": [
            {
                "disease_mondo": pair.disease_mondo,
                "moi": pair.moi,
                "state": pair.state,
                "headline": None if pair.state == "CONFLICT" else pair.headline,
                "assertions": _assertions(pair),
                "asof": asof,
            }
        ],
        "ot_check": ot_check,
        "flags": flags,
    }
    if gate == "not_replayable":
        return GateResult(block, "S09D-NOT_REPLAYABLE", {"date": as_of})
    if pair.state == "CONFLICT":
        tiers = "; ".join(f"{a.term}, {a.submitter}, {a.evaluated}" for a in pair.assertions)
        return GateResult(block, "VALIDITY_CONFLICT", {"tiers": tiers})
    if pair.state == "LIMITED_OR_BELOW":
        low = _lowest(pair.assertions)
        return GateResult(
            block,
            "VALIDITY_LIMITED_OR_BELOW",
            {"tier": low.term if low else "unknown", "panel": low.submitter if low else "unknown", "date": (low.evaluated if low else None) or "unknown"},
        )
    return GateResult(block)
