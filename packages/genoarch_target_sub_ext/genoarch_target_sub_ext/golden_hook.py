"""SB9-10: the golden-set hook for 9a and 9d (OWNER OD-055), and the build-time measures H1 to H3 of SB9 section 8.

The spec asks for a golden set of 20 genes reviewed by a geneticist (S09 backlog B14; OD-055). No such set exists, so this module is the HOOK: it
loads a set in a fixed shape, runs the 4c gate and the 9a state map over it with the IMP39 functions, and reports agreement with the reviewer's rows. Rows
that no reviewer read are never counted as agreement: with no reviewed rows the agreement status is `not_scored`, which is the interim label of OD-055
(DEFAULT_ASSUMED, wording `unreviewed`). No accuracy is claimed, and no threshold is invented for agreement (SB9 section 8, H3).

H1 (at least 0.90 of the genes with a haploinsufficiency score of 3 have a 4c state OK) is the spec's own pick; here it is arithmetic over whatever snapshot
the caller passes. On the SYNTHETIC snapshot it says nothing about real genes; the run on a real snapshot is NOT BUILT (no snapshot is available offline).
H2 is the hold rate over the pairs in the snapshot. H3 compares two assessors' categories on the same records.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from genoarch_target.models import S4cOutput
from genoarch_target.s9a_sensitivity import find_gene, score_state
from genoarch_target.s9d_gate import build_validity_gate

from .settings import DEFAULT_SETTINGS, SYNTHETIC_NOTICE, DecisionSettings, assumptions, wording_state

H1_FLOOR = 0.90  # SB9 section 8: "H1 at least 0.90 of HI-3 genes have 4c state OK (my pick)"
GATES = ("pass", "pass_with_notice", "hold", "not_replayable")


@dataclass(frozen=True)
class GoldenRow:
    gene: str
    disease: str
    reviewer_role: str | None = None
    expected_gate: str | None = None
    expected_hi_state: str | None = None


def load_golden_set(doc: Mapping[str, Any]) -> list[GoldenRow]:
    """Rows of a golden set. The document carries the synthetic notice; an expected gate must be one of the four gate words."""
    if doc.get("synthetic_notice") != SYNTHETIC_NOTICE:
        raise ValueError("a golden set document carries the synthetic notice")
    rows = []
    for item in doc["rows"]:
        if item.get("expected_gate") not in (None, *GATES):
            raise ValueError("expected_gate is one of the four gate words")
        rows.append(GoldenRow(item["gene"], item["disease"], item.get("reviewer_role"), item.get("expected_gate"), item.get("expected_hi_state")))
    return rows


def hi3_share(s4c: S4cOutput) -> dict[str, Any]:
    """H1: of the genes whose haploinsufficiency score is 3, the share that have a pair in state OK. `meets_floor` is None when there is no such gene."""
    hi3 = [g for g in s4c.genes if g.dosage is not None and g.dosage.hi == 3]
    ok = [g for g in hi3 if any(p.state == "OK" for p in g.pairs)]
    share = (len(ok) / len(hi3)) if hi3 else None
    return {
        "genes_hi3": len(hi3),
        "genes_hi3_with_ok_pair": len(ok),
        "share": share,
        "floor": H1_FLOOR,
        "meets_floor": None if share is None else share >= H1_FLOOR,
    }


def hold_rate(s4c: S4cOutput) -> dict[str, Any]:
    """H2, first half: how many pairs the gate holds. The rate is reported; nothing is claimed about whether it is right."""
    pairs = [p for g in s4c.genes for p in g.pairs]
    holds = [p for p in pairs if p.state in ("CONFLICT", "LIMITED_OR_BELOW")]
    return {"pairs": len(pairs), "holds": len(holds), "rate": (len(holds) / len(pairs)) if pairs else None}


def run_row(row: GoldenRow, s4c: S4cOutput, as_of: str) -> dict[str, Any]:
    """The gate word and the haploinsufficiency state that the IMP39 functions give for one row."""
    gate = build_validity_gate(s4c=s4c, gene_ids=[row.gene], disease_id=row.disease, as_of=as_of).block["gate"]
    record = find_gene(s4c, [row.gene])
    hi = score_state(record.dosage.hi if record and record.dosage else None, True)
    return {"gene": row.gene, "disease": row.disease, "gate": gate, "hi_state": hi}


def run_hook(rows: Sequence[GoldenRow], s4c: S4cOutput, as_of: str, settings: DecisionSettings = DEFAULT_SETTINGS) -> dict[str, Any]:
    """The hook report: per-row results, agreement with reviewed rows (`not_scored` when none), H1 and H2. SYNTHETIC input in, arithmetic out."""
    results = [run_row(r, s4c, as_of) for r in rows]
    reviewed = [(r, res) for r, res in zip(rows, results) if r.reviewer_role is not None]
    agree = [r.gene for r, res in reviewed if (r.expected_gate in (None, res["gate"])) and (r.expected_hi_state in (None, res["hi_state"]))]
    if not reviewed:
        agreement: dict[str, Any] = {"status": "not_scored", "reason": "no row was read by a reviewer"}
    else:
        agreement = {"status": "counted", "reviewed": len(reviewed), "agree": len(agree), "disagree": len(reviewed) - len(agree), "threshold": None}
    return {
        "block": "golden_hook",
        "rows": len(rows),
        "results": results,
        "agreement": agreement,
        "h1": hi3_share(s4c),
        "h2_hold_rate": hold_rate(s4c),
        "wording_state": wording_state(settings, "OD-055"),
        "accuracy_claimed": False,
        "assumptions": assumptions(settings, "OD-055"),
    }


def assessor_agreement(first: Mapping[str, str], second: Mapping[str, str]) -> dict[str, Any]:
    """H3: two assessors' categories on the same records. Counts only; no threshold. The two must cover the same record ids."""
    if set(first) != set(second):
        raise ValueError("both assessors cover the same records")
    differ = sorted(k for k in first if first[k] != second[k])
    return {"records": len(first), "agree": len(first) - len(differ), "differ": differ, "threshold": None}


__all__ = ["H1_FLOOR", "GoldenRow", "assessor_agreement", "hi3_share", "hold_rate", "load_golden_set", "run_hook", "run_row"]
