"""Writes `examples/release_candidate.synthetic.json`, the input of the worked example, from the tables below. Rerunning it changes nothing.

Every case, number, id and hash is invented (SYNTHETIC, not a real person). Run from the package folder: `python tools/build_example.py` (add
`--check` to compare only).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1]
for entry in (
    PACKAGE,
    PACKAGE.parent / "genoarch_schema",
    PACKAGE.parent / "genoarch_dag",
    PACKAGE.parent / "genoarch_qa",
    PACKAGE.parent / "genoarch_resources",
):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from genoarch_release_gate.t3 import manifest_digest  # noqa: E402
from genoarch_release_gate.worked_example import SYNTHETIC_NOTICE, r0_manifest_from  # noqa: E402

OUTPUT = PACKAGE / "examples" / "release_candidate.synthetic.json"


def _t3_rows() -> list[dict]:
    rows = []
    for i in range(1, 21):
        rows.append(
            {
                "case_id": f"T3-SYN-{i:03d}",
                "asof": f"2023-{(i % 12) + 1:02d}-{(i % 27) + 1:02d}",
                "stored_output": {"ranked_genes": ["SYNG1", "SYNG2", "SYNG3"], "score": round(0.5 + i / 100, 2)},
            }
        )
    return rows


def _leakage() -> dict:
    index_rows = [
        {"disease_id": "DIS-01", "source_ids": ["SRC-01", "SRC-02"]},
        {"disease_id": "DIS-02", "source_ids": ["SRC-03"]},
        {"disease_id": "DIS-03", "source_ids": ["SRC-04", "SRC-05"]},
        {"disease_id": "DIS-04", "source_ids": ["SRC-06"]},
        {"disease_id": "DIS-05", "source_ids": []},
    ]
    # (case id, disease, source, slice, disease top-1 hit, gene top-1 hit, confidence)
    table = [
        ("C-01", "DIS-01", "SRC-01", "evaluation", True, True, 0.90),
        ("C-02", "DIS-01", "SRC-02", "evaluation", True, True, 0.80),
        ("C-03", "DIS-01", "SRC-07", "evaluation", False, False, 0.60),
        ("C-04", "DIS-01", "SRC-08", "evaluation", True, False, 0.50),
        ("C-05", "DIS-02", "SRC-03", "evaluation", True, True, 0.85),
        ("C-06", "DIS-02", "SRC-03", "evaluation", False, True, 0.70),
        ("C-07", "DIS-02", "SRC-09", "evaluation", False, False, 0.40),
        ("C-08", "DIS-02", "SRC-10", "evaluation", False, False, 0.30),
        ("C-09", "DIS-03", "SRC-04", "evaluation", True, True, 0.95),
        ("C-10", "DIS-03", "SRC-05", "evaluation", True, True, 0.90),
        ("C-11", "DIS-03", None, "evaluation", True, False, 0.55),
        ("C-12", "DIS-04", "SRC-06", "evaluation", False, True, 0.55),
        ("C-13", "DIS-04", "SRC-11", "evaluation", True, False, 0.65),
        ("C-14", "DIS-04", "SRC-12", "evaluation", False, False, 0.20),
        ("C-15", "DIS-05", "SRC-13", "evaluation", True, True, 0.35),
        ("C-16", "DIS-05", "SRC-14", "evaluation", False, False, 0.25),
        ("K-01", "DIS-01", "SRC-01", "calibration", True, True, 0.70),
        ("K-02", "DIS-02", "SRC-15", "calibration", False, False, 0.45),
        ("K-03", "DIS-02", "SRC-16", "calibration", False, True, 0.35),
        ("K-04", "DIS-03", "SRC-04", "calibration", True, True, 0.80),
        ("K-05", "DIS-04", "SRC-17", "calibration", False, False, 0.30),
        ("K-06", "DIS-04", "SRC-18", "calibration", True, False, 0.50),
        ("K-07", "DIS-05", "SRC-19", "calibration", False, False, 0.20),
        ("K-08", "DIS-05", "SRC-20", "calibration", False, True, 0.40),
    ]
    cases = [
        {"case_id": c, "disease_id": d, "source_id": s, "slice": sl, "hits": {"disease top-1": h1, "gene top-1": h2}, "confidence": conf}
        for c, d, s, sl, h1, h2, conf in table
    ]
    return {
        "record_id": "SYNTH-EVAL-002",
        "pins": {"hpo": "release B (synthetic)", "phenopacket_store": "0.1.27"},
        "split_unit": "disease",
        "label_type": "latest-release",
        "date_granularity": "per case",
        "metrics": ["disease top-1", "gene top-1"],
        "index_rows": index_rows,
        "cases": cases,
    }


def _golden() -> dict:
    def case(case_id: str, field: dict, extra: dict) -> dict:
        return {
            "case_id": case_id,
            "tier": "T1",
            "synthetic": True,
            "input_ref": "invented phenotype set with placeholder term ids",
            "stage_scope": ["S01"],
            "expected": {"output_hash": extra["hash"], "fields": field},
            "licence_class": "A",
            "use": "regression_only",
            "approved_by": ["owner", "second-reviewer"],
            "approved_on": "2026-12-23",
        }

    cases = [
        case(
            "SYN-014",
            [
                {"path": "genes[0:3]", "rule": "rank_set", "value": ["G1", "G2", "G3"]},
                {"path": "calibrated_confidence", "rule": "abs_tol", "value": 0.5, "abs_tol": 1e-9},
            ],
            {"hash": "SYNTHETIC-HASH-0001"},
        ),
        case("SYN-021", [{"path": "diseases[0]", "rule": "exact", "value": "D4"}], {"hash": "SYNTHETIC-HASH-0002"}),
    ]
    register = {
        "label": "SYNTHETIC register of quoted numbers; every entry is invented",
        "entries": [
            {
                "number_id": "N-001",
                "description": "Top disease for reference case SYN-021",
                "case_id": "SYN-021",
                "path": "diseases[0]",
                "quoted_in": ["README (synthetic)"],
                "as_of_label": "latest release",
            },
            {
                "number_id": "N-002",
                "description": "Ranking of genes for reference case SYN-014",
                "case_id": "SYN-014",
                "path": "genes[0:3]",
                "quoted_in": ["notes (synthetic)"],
                "as_of_label": "latest release",
            },
            {
                "number_id": "N-003",
                "description": "A number quoted for a case that the manifest does not hold",
                "case_id": "SYN-099",
                "path": "score",
                "quoted_in": ["notes (synthetic)"],
                "as_of_label": "latest release",
            },
        ],
    }
    return {
        "cases": cases,
        "actual_outputs": {"SYN-014": {"genes": ["G1", "G3", "G2"], "calibrated_confidence": 0.5}, "SYN-021": {"diseases": ["D7"]}},
        "delta": {"minimal_sets": [["hpo"]], "code_only_replay": "same", "unattributable": []},
        "resource_kinds": {"hpo": "data pin"},
        "update": {
            "case_id": "SYN-021",
            "new_fields": [{"path": "diseases[0]", "rule": "exact", "value": "D7"}],
            "approvers": ["owner", "second-reviewer"],
            "one_approver": ["owner"],
            "reason": "the ontology release moved the top disease (synthetic)",
            "approved_on": "2026-12-25",
            "update_commit": "synthetic-commit-b",
            "code_commit": "synthetic-commit-a",
        },
        "register": register,
    }


def _registry() -> dict:
    sha = ["0123456789abcdef0123456789abcdef01234567", "1123456789abcdef0123456789abcdef01234567", "2123456789abcdef0123456789abcdef01234567"]
    return {
        "licence_rows": {
            "v1": {"resource_id": "L02B-SYNTH-01", "licence_class": "OPEN_CC_BY", "note": "synthetic fixture row"},
            "v2": {"resource_id": "L02B-SYNTH-02", "licence_class": "UNKNOWN", "note": "synthetic fixture row, class unresolved"},
            "v3": {"resource_id": "L02B-SYNTH-03", "licence_class": "OPEN_CC0", "note": "synthetic fixture row"},
        },
        "revisions": sha,
        "steps": ["seed", "promote:1", "register:2", "promote:2", "register:3", "promote:3", "rollback"],
    }


def _phase_b() -> dict:
    def rec(event_id, row, unit, asof, observed, evidence, source, maturity=None, approval_year=None):
        return {
            "event_id": event_id,
            "row_id": row,
            "unit_id": unit,
            "output_frozen_asof": asof,
            "label_observed": observed,
            "label_evidence_date": evidence,
            "label_source": source,
            "knowledge_maturity": maturity,
            "approval_year": approval_year,
        }

    records = [
        rec("E-001", "PB-S11", "TGT-1", "2018-12-31", True, "2019-03-01", "SRC-CHEMBL"),
        rec("E-002", "PB-S11", "TGT-2", "2018-12-31", False, "2019-06-01", "SRC-CHEMBL"),
        rec("E-003", "PB-S11", "TGT-3", "2018-12-31", True, "2019-07-10", "SRC-CHEMBL"),
        rec("E-004", "PB-S11", "TGT-3", "2018-12-31", None, None, "SRC-CHEMBL"),
        rec("E-005", "PB-S13", "UNIT-1", "2024-01-04", False, "2024-05-02", "SRC-SCREENS"),
        rec("E-006", "PB-S13", "UNIT-2", "2024-01-04", True, "2024-06-02", "SRC-SCREENS"),
        rec("E-007", "PB-S09", "GENE-1", "2024-01-04", True, "2024-03-03", "SRC-G2P", "class-A"),
        rec("E-008", "PB-S09", "GENE-2", "2024-01-04", False, "2024-03-04", "SRC-G2P", "class-A"),
        rec("E-009", "PB-S09", "GENE-3", "2024-01-04", True, "2024-03-05", "SRC-G2P", "class-B"),
        rec("E-010", "PB-E2E", "PAIR-1", "2023-06-30", True, "2024-02-01", "SRC-OT", "mature"),
        rec("E-011", "PB-E2E", "PAIR-2", "2023-06-30", False, "2024-03-01", "SRC-OT", "early"),
        rec("E-012", "PB-E2E", "PAIR-3", "2023-06-30", True, None, "SRC-OT", "mature", 2024),
        rec("E-013", "PB-E2E", "PAIR-4", "2023-06-30", True, "2023-05-01", "SRC-OT", "early"),
        rec("E-014", "PB-E2E", "PAIR-5", "2023-06-30", None, None, "SRC-OT", "early"),
        rec("E-015", "PB-NONE", "X-1", "2023-06-30", None, None, "SRC-OT"),
    ]
    sources = [
        {"source_id": "SRC-CHEMBL", "name": "ChEMBL archives (fixture)", "licence_class": "OPEN_SHAREALIKE"},
        {"source_id": "SRC-SCREENS", "name": "screens outside the engines' training inventories (fixture)", "licence_class": "UNKNOWN"},
        {"source_id": "SRC-G2P", "name": "G2P snapshots (fixture)", "licence_class": "UNKNOWN"},
        {"source_id": "SRC-OT", "name": "Open Targets timestamps (fixture)", "licence_class": "OPEN_CC0"},
    ]
    return {
        "records": records,
        "label_sources": sources,
        "sources_by_row": {"PB-S09": ["SRC-G2P"], "PB-S11": ["SRC-CHEMBL"], "PB-S13": ["SRC-SCREENS"], "PB-E2E": ["SRC-OT"]},
        "s13_inventory_known": False,
    }


def build() -> dict:
    """The whole example input as plain data."""
    t3 = _t3_rows()
    return {
        "synthetic_notice": SYNTHETIC_NOTICE,
        "description": "One invented release candidate that touches every part of the package. Nothing here comes from a real run or a real person.",
        "release": {"release_id": "R1-rc3-SYNTHETIC", "date": "2026-12-25", "target": "R1"},
        "registry_rows": ["S01-A1", "S01-A5", "S05-A2", "S08-a", "S08-b", "SL10-GOLDEN", "EVAL-LEAKAGE", "SL10-NOTES", "SL10-RUO-LINT", "STEP-2a"],
        "pins_before": {"hpo": "release A (synthetic)", "phenopacket_store": "0.1.27"},
        "pins_after": {"hpo": "release B (synthetic)", "phenopacket_store": "0.1.27"},
        "hpo": {"version": "release B (synthetic)", "date": "2026-11-01"},
        "ruo_notice": None,
        "changes": {
            "Added": ["Reference case SYN-ABS-01 for the no-measured-actives abstention."],
            "Changed": ["Phenotype ontology release A to release B (version and date are shown; the content is not altered)."],
        },
        "earlier_releases": [
            {"release_id": "R1-rc1-SYNTHETIC", "date": "2026-12-20", "yanked": True, "reason": "a reference case changed without an attribution"},
            {"release_id": "R1-rc2-SYNTHETIC", "date": "2026-12-23", "yanked": False, "reason": None},
        ],
        "golden": _golden(),
        "t3": {"cases": t3, "r0_frozen_digest": manifest_digest(r0_manifest_from(t3))},
        "leakage": _leakage(),
        "registry": _registry(),
        "phase_b": _phase_b(),
    }


def render(data: dict) -> str:
    """The JSON text written to the examples folder."""
    return json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main(argv: list) -> int:
    text = render(build())
    if "--check" in argv:
        return 0 if OUTPUT.exists() and OUTPUT.read_text(encoding="utf-8") == text else 1
    OUTPUT.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
