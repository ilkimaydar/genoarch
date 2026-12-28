"""Regenerates examples/cases/*.synthetic.json (SYNTHETIC inputs, one per rule path). Standard library only.

Run from the package folder: `python3 -I examples/make_cases.py`. The golden outputs next to them are written by
`GENOARCH_UPDATE_GOLDEN=1 python -m pytest tests/test_golden.py` (review the diff first). Nothing here is a real variant, gene, person or measurement;
every file says so in its `_synthetic` header.
"""

import json
from pathlib import Path
from typing import Any, Optional, Sequence

HEADER = "SYNTHETIC, not a real person. Invented values for a worked example; not a real variant, gene, patient or measurement. Research use only."
VID = "12-100000100-G-A"
RARE = {"dataset": "gnomad_r4", "state": "RARE_RESOLVED", "pm2_eligible": True, "ba1_candidate": False, "bs1_candidate": False}


def variant(
    vid: str = VID, consequence: str = "missense_variant", scores: Optional[dict[str, float]] = None, freq: Optional[dict[str, Any]] = RARE, **vep: Any
) -> dict[str, Any]:
    block = {"id": vid, "vep": {"gene": "GENE_B", "consequence": consequence, **vep}, "scores": scores or {}}
    if freq is not None:
        block["freq"] = freq
    return block


def item(code: str, strength: str, citation: str = "pmid:1000001", **extra: Any) -> dict[str, Any]:
    return {
        "variant": VID,
        "code": code,
        "strength": strength,
        "citation": citation,
        "as_of": "2026-01-15",
        "origin": "person",
        "asserted_by_ref": "rev_a",
        **extra,
    }


def case(case_id: str, note: str, variants: Sequence[dict[str, Any]], user_evidence: Sequence[dict[str, Any]] = (), **more: Any) -> dict[str, Any]:
    params = {"primary_predictor": "alphamissense", "second_predictor": "esm1b", "licence_mode": "open_only", **more.pop("params", {})}
    return {
        "_synthetic": HEADER,
        "_case": note,
        "case_id": case_id,
        "build": "GRCh38",
        "variants": variants,
        "user_evidence": list(user_evidence),
        "params": params,
        **more,
    }


AM = {"alphamissense": 0.93, "esm1b": -13.0}
CASES = {
    "02_no_evidence": case(
        "SYN-0102",
        "No criterion can be evaluated: the tier is withheld and the message says this is not an uncertain-significance result.",
        [variant(freq=None)],
    ),
    "03_licence_denied": case(
        "SYN-0103",
        "REVEL is the declared primary predictor in an open_only run: refused, with the licence reason.",
        [variant(scores={"revel": 0.95})],
        params={"primary_predictor": "revel", "second_predictor": None},
    ),
    "04_person_entered": case(
        "SYN-0104",
        "One person-entered item is accepted; three are refused (withheld by design, automated, bad citation).",
        [variant(scores=AM)],
        [item("PS3", "moderate"), item("PP5", "supporting", "pmid:1000002"), item("PM2", "supporting", "pmid:1000003"), item("PS4", "strong", "see my notes")],
    ),
    "05_criteria_conflict": case(
        "SYN-0105",
        "Strong evidence in opposite directions: no tier, a reviewer is asked.",
        [variant(scores=AM)],
        [item("PS3", "strong"), item("BS2", "strong", "pmid:1000002")],
    ),
    "06_firm_tier_withheld": case(
        "SYN-0106",
        "Points reach the P range but no validation table exists: the tier is withheld with the gate message.",
        [variant(scores=AM)],
        [item("PS2", "strong"), item("PS3", "strong", "pmid:1000002"), item("PS4", "strong", "pmid:1000003")],
    ),
    "07_asof_before_table": case(
        "SYN-0107",
        "A run dated before the earliest calibration table: PP3/BP4 is withheld and the table date is named.",
        [variant(scores=AM)],
        as_of="2024-01-04",
    ),
    "08_loss_of_function": case(
        "SYN-0108",
        "PVS1 needs an established loss-of-function mechanism, a high-confidence flag and a predicted NMD consequence; here all hold.",
        [variant(consequence="stop_gained", lof="HC", nmd=True)],
        gene_context={"GENE_B": {"moi": "AD", "mechanism": "LoF"}},
    ),
    "09_mechanism_cap": case(
        "SYN-0109",
        "A gain-of-function mechanism caps PP3 at Supporting and shows a banner.",
        [variant(scores={"alphamissense": 0.995, "esm1b": -30.0})],
        gene_context={"GENE_B": {"moi": "AD", "mechanism": "GoF"}},
    ),
}

if __name__ == "__main__":
    folder = Path(__file__).resolve().parent / "cases"
    folder.mkdir(exist_ok=True)
    for name, data in CASES.items():
        (folder / f"{name}.synthetic.json").write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {len(CASES)} cases")
