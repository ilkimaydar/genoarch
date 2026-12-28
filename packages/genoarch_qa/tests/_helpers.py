"""Builders for valid documents, so that each test breaks exactly one thing."""
from __future__ import annotations

import copy
from typing import Any, Optional

from genoarch_qa import rules

THRESHOLD = {"spec": "S01", "section": "8", "text": "invented threshold text for a synthetic row"}


def row(cid: str = "S01-A1", cls: str = "blocker", status: str = "PASS", reason: Optional[str] = None, measured: Any = "ok", alpha: Optional[float] = None,
        note: Optional[str] = None) -> dict[str, Any]:
    """A gate row document; NOT_RUN and BLOCKED rows get a reason and no measured value unless told otherwise."""
    unmeasured = status in ("NOT_RUN", "BLOCKED")
    out: dict[str, Any] = {"criterion_id": cid, "class": cls, "alpha": alpha, "measured": None if unmeasured else measured,
                           "threshold_ref": copy.deepcopy(THRESHOLD), "status": status}
    if unmeasured:
        out["reason_code"] = reason or ("LABELS_UNOBTAINABLE" if status == "BLOCKED" else "NOT_RUN")
    if note:
        out["note"] = note
    return out


def verdict(rows: list[dict[str, Any]], unattributed: int = 0, target: str = "R1") -> dict[str, Any]:
    """A gate verdict document whose verdict, message and resolved_by follow the SL10 rules."""
    tuples = [(r["criterion_id"], r["class"], r["status"], r.get("reason_code")) for r in rows]
    decided = rules.decide((t[1:] for t in tuples), unattributed)
    doc: dict[str, Any] = {"release_id": "R1-test-SYNTHETIC", "target": target, "pins": {"hpo": "release B (synthetic)"}, "rows": rows,
                           "golden_diff": {"identical": 3, "changed_attributed": 0, "changed_unattributed": unattributed}, "verdict": decided}
    if decided == "ABSTAINED_NO_DECISION":
        first = rules.first_abstaining(tuples)
        assert first is not None
        doc["message"] = rules.abstention_message(first[0], first[3] or "NOT_RUN")
        doc["resolved_by"] = rules.resolved_by(first[0], first[3] or "NOT_RUN")
    return doc


def case(**over: Any) -> dict[str, Any]:
    """A valid T1 golden case document."""
    doc: dict[str, Any] = {
        "case_id": "SYN-001", "tier": "T1", "synthetic": True, "input_ref": "invented phenotype set with placeholder term ids",
        "stage_scope": ["S01"], "asof": None,
        "expected": {"output_hash": "SYNTHETIC-HASH-0001", "fields": [
            {"path": "genes[0:3]", "rule": "rank_set", "value": ["G1", "G2", "G3"]},
            {"path": "calibrated_confidence", "rule": "abs_tol", "value": 0.5, "abs_tol": 1e-9}]},
        "licence_class": "A", "use": "regression_only", "approved_by": ["owner", "second-reviewer"], "approved_on": "2026-12-23",
    }
    doc.update(over)
    return doc


def t2_case(**over: Any) -> dict[str, Any]:
    """A valid T2 case (by reference)."""
    doc = case(case_id="T2-SYN-0001", tier="T2", input_ref=None, source_ref={"resource": "phenopacket_store", "tag": "0.1.27", "id": "PMID_SYNTHETIC_1",
                                                                              "sha256": "SYNTHETIC-PLACEHOLDER"})
    del doc["input_ref"]
    doc.update(over)
    return doc


def t3_case(**over: Any) -> dict[str, Any]:
    """A valid T3 case (as-of replay)."""
    doc = t2_case(case_id="T3-SYN-001", tier="T3", asof="2024-01-04", replay={"runs": 2, "must_match": "output_hash"},
                  expected={"output_hash": "SYNTHETIC-HASH-0004"})
    doc.update(over)
    return doc


def manifest(cases: Optional[list[dict[str, Any]]] = None, **over: Any) -> dict[str, Any]:
    """A valid golden manifest document."""
    doc: dict[str, Any] = {
        "_label": "SYNTHETIC test manifest", "manifest_version": "synthetic-1",
        "pins": {"phenopacket_store": {"tag": "0.1.27", "sha256": "SYNTHETIC-PLACEHOLDER"}},
        "tiers": {"T1": "invented", "T2": "by reference", "T3": "as-of replay"},
        "cases": cases if cases is not None else [case()],
        "abstention_code_map": [{"stage": "S11", "stage_code": "NO_MEASURED_ACTIVES", "a10_reason": "no_evidence_found"}],
        "rules": ["a rule in words"],
    }
    doc.update(over)
    return doc


def record(**over: Any) -> dict[str, Any]:
    """A valid, complete leakage record with the label-only guard result (no intervention yet)."""
    doc: dict[str, Any] = {
        "record_id": "SYNTH-EVAL-001",
        "declared": {"pins": {"hpo": "release B (synthetic)"}, "split_unit_made_disjoint": "disease",
                     "reference_date_rule": "earliest of four PubMed date fields", "label_type": "latest-release", "date_granularity": "per case"},
        "own_source_overlap": {"definition": "the case's source publication is cited in index rows of its own disease", "calibration_share": 0.5,
                               "evaluation_share": 0.7},
        "stratified_metrics": [{"metric": "disease top-1", "overlap": 0.6, "no_overlap": 0.3, "within_disease_difference": 0.25},
                               {"metric": "ECE", "overlap": 0.15, "no_overlap": 0.1}],
        "shift_check": {"overlap_share_difference": 0.2, "tolerated_shift": "UNSET: first baseline needed", "per_stratum_ece_reported": True},
        "intervention": {"kind": "none yet", "planned": ["own-source deletion rerun"]},
        "guard_result": {"status": "PASS_WITH_LABEL",
                         "may_publish": "numbers only as 'latest-release, 70% own-source overlap' beside each headline number",
                         "accuracy_claim_allowed": False, "golden_cases_use": "regression_only"},
    }
    doc.update(over)
    return doc


def unstratified_record(**over: Any) -> dict[str, Any]:
    """A valid record with nothing declared: the guard refuses it with the exact SL10 message."""
    doc: dict[str, Any] = {
        "record_id": "SYNTH-EVAL-002",
        "declared": {"pins": {"hpo": "release B (synthetic)"}, "split_unit_made_disjoint": "not stated", "reference_date_rule": None, "label_type": None},
        "own_source_overlap": None, "stratified_metrics": [],
        "guard_result": {"status": "LEAKAGE_UNSTRATIFIED", "may_publish": "nothing",
                         "message": rules.abstention_message("EVAL-LEAKAGE", "LEAKAGE_UNSTRATIFIED"), "resolved_by": rules.RESOLVED_BY["LEAKAGE_UNSTRATIFIED"]},
    }
    doc.update(over)
    return doc


def deep(doc: dict[str, Any]) -> dict[str, Any]:
    """A deep copy, so a test can edit it."""
    return copy.deepcopy(doc)
