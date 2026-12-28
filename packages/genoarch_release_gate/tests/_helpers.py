"""Builders shared by the tests. Every case here is SYNTHETIC (invented ids and numbers)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from genoarch_qa import GoldenCase, LeakageRecord
from genoarch_release_gate import CaseRow, IndexRow, build_leakage_record, declared_from

PACKAGE = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).resolve().parent / "fixtures"
EXAMPLE = PACKAGE / "examples" / "release_candidate.synthetic.json"
GOLDEN_DIR = Path(__file__).resolve().parents[1] / "examples"
SYNTHETIC_NOTICE = "SYNTHETIC, not a real person"
PINS = {"hpo": "release B (synthetic)", "phenopacket_store": "0.1.27"}


def load_example() -> dict[str, Any]:
    """The worked example's input as parsed JSON."""
    return json.loads(EXAMPLE.read_text(encoding="utf-8"))


def t1_case(
    case_id: str = "SYN-A",
    value: Any = "D1",
    output_hash: Optional[str] = "SYNTHETIC-HASH-0001",
    use: str = "regression_only",
    leakage_record_id: Optional[str] = None,
) -> GoldenCase:
    """A SYNTHETIC T1 case with one exact field rule."""
    expected: dict[str, Any] = {"fields": [{"path": "disease", "rule": "exact", "value": value}]}
    if output_hash is not None:
        expected["output_hash"] = output_hash
    data: dict[str, Any] = {
        "case_id": case_id,
        "tier": "T1",
        "synthetic": True,
        "input_ref": "invented phenotype set",
        "stage_scope": ["S01"],
        "expected": expected,
        "licence_class": "A",
        "use": use,
        "approved_by": ["owner", "second-reviewer"],
        "approved_on": "2026-12-23",
    }
    if leakage_record_id is not None:
        data["leakage_record_id"] = leakage_record_id
    return GoldenCase.model_validate(data)


def case_row(
    case_id: str, disease: str, source: Optional[str], slice_name: str, hit: bool, conf: Optional[float] = 0.5, metric: str = "disease top-1"
) -> CaseRow:
    """One evaluation case."""
    return CaseRow(case_id=case_id, disease_id=disease, source_id=source, slice=slice_name, hits={metric: hit}, confidence=conf)


def toy_cases() -> tuple[list[CaseRow], list[IndexRow]]:
    """Two diseases with both strata: A (overlap 2 of 2 hits, others 1 of 2) and B (overlap 0 of 1, others 1 of 3). The Mantel-Haenszel difference is
    exactly 1/7."""
    index = [IndexRow(disease_id="DA", source_ids=("S1", "S2")), IndexRow(disease_id="DB", source_ids=("S3",))]
    cases = [
        case_row("A1", "DA", "S1", "evaluation", True),
        case_row("A2", "DA", "S2", "evaluation", True),
        case_row("A3", "DA", "S8", "evaluation", True),
        case_row("A4", "DA", "S9", "evaluation", False),
        case_row("B1", "DB", "S3", "evaluation", False),
        case_row("B2", "DB", "S7", "evaluation", True),
        case_row("B3", "DB", "S6", "evaluation", False),
        case_row("B4", "DB", "S5", "evaluation", False),
        case_row("K1", "DA", "S1", "calibration", True),
        case_row("K2", "DB", "S4", "calibration", False),
    ]
    return cases, index


def toy_record(intervention: Any = None) -> LeakageRecord:
    """A complete leakage record built from the toy cases."""
    cases, index = toy_cases()
    return build_leakage_record("TOY-001", declared_from(PINS, "disease", "latest-release", "per case"), cases, index, ["disease top-1"], intervention)


def example_record() -> LeakageRecord:
    """The leakage record of the worked example (the same code path as the example)."""
    ldata = load_example()["leakage"]
    cases = [CaseRow.model_validate(c) for c in ldata["cases"]]
    index = [IndexRow.model_validate(r) for r in ldata["index_rows"]]
    return build_leakage_record(
        ldata["record_id"], declared_from(ldata["pins"], ldata["split_unit"], ldata["label_type"], ldata["date_granularity"]), cases, index, ldata["metrics"]
    )
