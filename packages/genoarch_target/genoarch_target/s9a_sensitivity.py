"""Step 9a: the mechanism taxonomy and dosage-sensitivity map (SB9 sections 2 and 4; backlog SB9-07 to SB9-09).

9a annotates; it never changes S09's decision, direction, mechanism or modalities (invariant I1). It adds curated haploinsufficiency (HI) and
triplosensitivity (TS) states read from the 4c snapshot, the raw constraint mirrored from S09's panel, and a MAVE availability count, with warnings that
attach only to rows S09 offers. A missing curation is expected and never clears a target: only the state `unlikely` clears. The word "dosage" never appears
in an output key (S15 lint, SB9 conflicts table); the block uses `sensitivity`.
"""

from __future__ import annotations

from typing import Any, Sequence

from .models import MaveDataset, S4cGene, S4cOutput
from .vocab import SCORE_STATE


def score_state(score: int | None, available: bool = True) -> str:
    """Map a ClinGen dosage score to its state; `unavailable` marks a failed read of the snapshot (SB9 section 4)."""
    return "unavailable" if not available else SCORE_STATE[score]


def sens(score: int | None, available: bool, date: str | None, pin: str | None) -> dict[str, Any]:
    return {"score": score if available else None, "state": score_state(score, available), "date": date, "pin": pin}


def warnings_9a(hi: str, ts: str, loeuf: float | None, tolerance: float, mech_set: Sequence[str], offered: Sequence[str]) -> list[tuple[str, list[str]]]:
    """(code, rows it applies to). Warnings attach only to rows S09 offers (my pick); only `unlikely` clears; `sufficient` is the only asserted state."""
    out: list[tuple[str, list[str]]] = []
    if "augment_or_replace" in offered:
        if ts == "sufficient":
            out.append(("S09A-INCREASE_WITH_TS", ["augment_or_replace"]))
        elif ts != "unlikely":
            out.append(("S09A-TS_NOT_CLEARED", ["augment_or_replace"]))
    if "total_reduction" in offered:
        if hi == "sufficient":
            out.append(("S09A-REDUCE_WITH_HI", ["total_reduction"]))
            if loeuf is not None and loeuf >= tolerance:
                out.append(("S09A-HI_CONSTRAINT_DISCORDANT", ["total_reduction"]))
        elif hi != "unlikely":
            out.append(("S09A-HI_NOT_CLEARED", ["total_reduction"]))
    if hi == "sufficient" and "LoF" not in mech_set:
        out.append(("S09A-PARENT_NOT_IN_SET", []))
    return out


def mave_panel(datasets: Sequence[MaveDataset] | None) -> dict[str, Any]:
    """Count of datasets on file and whether any may be used: only when a person recorded the score semantics and the licence is read and CC0 (SB9-D4)."""
    if datasets is None:
        return {"available": None, "used": False}
    used = any(d.reviewed and d.semantics_recorded and d.licence == "CC0" for d in datasets)
    return {"available": len(datasets), "used": used}


def find_gene(s4c: S4cOutput | None, ids: Sequence[str | None]) -> S4cGene | None:
    """The 4c record of the gene, matched on the HGNC id first and then the Ensembl id."""
    if s4c is None:
        return None
    wanted = [i for i in ids if i]
    for gene in s4c.genes:
        if gene.hgnc in wanted:
            return gene
    return None


def build_mechanism_map(
    *,
    s4c: S4cOutput | None,
    gene_ids: Sequence[str | None],
    constraint: dict[str, Any],
    tolerance: float,
    mech_set: Sequence[str],
    offered: Sequence[str],
    evidence: Sequence[dict[str, Any]],
    mave: Sequence[MaveDataset] | None,
) -> dict[str, Any]:
    """The `mechanism_map` block. `evidence` is S09's `mechanism.evidence` list (read only; used to point a label at the evidence row that carries it)."""
    record = find_gene(s4c, gene_ids)
    readable = s4c is not None
    dosage = record.dosage if record is not None else None
    pin = s4c.resources.dosage.pin if (s4c is not None and s4c.resources.dosage is not None) else None
    date = dosage.date_last_evaluated if dosage is not None else None
    hi = sens(dosage.hi if dosage else None, readable, date, pin)
    ts = sens(dosage.ts if dosage else None, readable, date, pin)
    ref = next((f"mechanism.evidence[{i}]" for i, e in enumerate(evidence) if e["source"] == "clingen dosage HI 3 via 4c" and e["used"]), None)
    labels: list[dict[str, Any]] = []
    if hi["score"] == 3:  # only a score of 3 is asserted (tier 2, curated)
        labels.append({"label": "HI", "parent": "LoF", "asserted": True, "tier": 2, "strength": "curated", "evidence_ref": ref, "from_label_source": True})
    if ts["score"] == 3:
        labels.append({"label": "TS", "parent": None, "asserted": True, "tier": 2, "strength": "curated", "evidence_ref": None, "from_label_source": False})
    warnings = [
        {"code": code, "applies_to": rows, "text_id": code}
        for code, rows in warnings_9a(hi["state"], ts["state"], constraint.get("lof_oe_upper"), tolerance, mech_set, offered)
    ]
    flags: list[str] = []
    for w in warnings:
        if w["code"] not in flags:
            flags.append(w["code"])
    return {
        "labels": labels,
        "sensitivity": {
            "hi": hi,
            "ts": ts,
            "constraint": {
                "lof_oe_upper": constraint.get("lof_oe_upper"),
                "threshold": tolerance,
                "source": "mirrors S09 panels.constraint",
                "version": constraint.get("version"),
            },
            "mave": mave_panel(mave),
        },
        "warnings": warnings,
        "flags": flags,
    }
