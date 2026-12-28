"""Deterministic producers of the golden artifacts. `test_golden_files` compares them with the stored files, and the hash-seed test runs `digest()` in
subprocesses. Every input here is invented; nothing reads the network, the clock or the spec directory."""
from __future__ import annotations

import hashlib
import json
from typing import Any, Callable

from genoarch_qa import cli, engine, golden, leakage, notes, registry, rules, wording
from genoarch_qa.models import GateVerdict, GoldenCase, GoldenDiff, GoldenManifest, LeakageRecord
from genoarch_qa.notes import NumbersRegister
from genoarch_schema.canonical import sha256_hex

from . import _helpers as h

PINS = {"hpo": "release B (synthetic)", "store": "tag-1 (synthetic)"}
RELEASE_ID = "R1-golden-SYNTHETIC"


def _dump(doc: Any) -> str:
    return json.dumps(doc, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def _measurement(cid: str, status: str, measured: Any = None, reason: Any = None, pins: Any = None) -> engine.Measurement:
    return engine.Measurement(criterion_id=cid, status=status, measured=measured, reason_code=reason, pins=dict(PINS if pins is None else pins))


def _summary(verdict: GateVerdict) -> dict[str, Any]:
    counts: dict[str, int] = {}
    for row in verdict.rows:
        counts[row.status] = counts.get(row.status, 0) + 1
    return {
        "verdict": verdict.verdict, "target": verdict.target, "rows": len(verdict.rows), "status_counts": dict(sorted(counts.items())),
        "golden_diff": verdict.golden_diff.model_dump(), "message": verdict.message, "resolved_by": verdict.resolved_by,
        "full_verdict_json_sha256": hashlib.sha256(cli.verdict_json(verdict).encode("utf-8")).hexdigest(),
        "first_rows": [r.model_dump(mode="json", by_alias=True) for r in verdict.rows[:3]],
    }


def verdict_scenarios() -> str:
    reg = registry.load_registry()
    scenarios = {
        "hold_one_blocker_fails": [_measurement("S04-A1", "PASS", "mismatch only at point 6"), _measurement("S04-A2", "FAIL", "103 of 104")],
        "abstained_nothing_else_measured": [_measurement("S04-A1", "PASS", "mismatch only at point 6")],
        "abstained_measured_on_other_pins": [_measurement("S01-A1", "PASS", "ok", pins={"hpo": "release C (synthetic)", "store": "tag-1 (synthetic)"})],
    }
    out = {name: _summary(engine.evaluate(reg, "R1", RELEASE_ID, PINS, ms)) for name, ms in scenarios.items()}
    unattributed = engine.evaluate(reg, "R1", RELEASE_ID, PINS, [_measurement("S04-A1", "PASS", "ok")],
                                   golden_diff=GoldenDiff(identical=4, changed_attributed=1, changed_unattributed=1))
    out["hold_unattributed_golden_change"] = _summary(unattributed)
    return _dump(out)


def release_verdict() -> str:
    rows = [h.row("S01-A1"), h.row("S01-A2", "fail_closed", "FALLBACK", measured="fallback used"), h.row("S01-R1", "report_only", "REPORTED", measured=0.5),
            h.row("S01-B1", "blocked_allowed", "BLOCKED", reason="LABELS_UNOBTAINABLE")]
    doc = h.verdict(rows)
    return cli.verdict_json(GateVerdict.model_validate(doc))


def abstention_messages() -> str:
    lines = []
    for code in sorted(rules.RESOLVED_BY):
        lines.append(f"{code}\n  message:     {rules.abstention_message('EXAMPLE-ID', code)}\n  resolved by: {rules.resolved_by('EXAMPLE-ID', code)}")
    return "\n".join(lines) + "\n"


def registry_summary() -> str:
    reg = registry.load_registry()
    by_class: dict[str, int] = {}
    by_stage: dict[str, int] = {}
    by_threshold: dict[str, int] = {}
    for c in reg.criteria:
        by_class[c.class_] = by_class.get(c.class_, 0) + 1
        by_stage[c.stage] = by_stage.get(c.stage, 0) + 1
        by_threshold[c.threshold_status] = by_threshold.get(c.threshold_status, 0) + 1
    doc = {
        "criteria": len(reg.criteria), "r1": len(registry.criteria_for(reg, "R1")), "r2": len(registry.criteria_for(reg, "R2")),
        "by_class": dict(sorted(by_class.items())), "by_stage": dict(sorted(by_stage.items())), "by_threshold_status": dict(sorted(by_threshold.items())),
        "no_test_yet": sorted(c.criterion_id for c in reg.criteria if not c.test_exists),
        "canonical_sha256": sha256_hex(reg.model_dump(mode="json", by_alias=True)),
    }
    return _dump(doc)


def _notes_inputs() -> tuple[GoldenManifest, GoldenManifest, NumbersRegister]:
    def case(case_id: str, fields: list[dict[str, Any]]) -> dict[str, Any]:
        return h.case(case_id=case_id, expected={"fields": fields})

    def manifest(genes: list[str], disease: str, share: float) -> GoldenManifest:
        return GoldenManifest.model_validate(h.manifest([
            case("SYN-014", [{"path": "genes[0:3]", "rule": "rank_set", "value": genes}]),
            case("SYN-021", [{"path": "diseases[0]", "rule": "exact", "value": disease}]),
            case("SYN-030", [{"path": "share", "rule": "abs_tol", "value": share, "abs_tol": 0.001}]),
            case("SYN-040", [{"path": "same", "rule": "exact", "value": 1}])]))

    entries = [
        {"number_id": "N-GENES", "description": "Ranking of genes for reference case SYN-014", "case_id": "SYN-014", "path": "genes[0:3]",
         "quoted_in": ["README"], "as_of_label": "latest release"},
        {"number_id": "N-DISEASE", "description": "Top disease for reference case SYN-021", "case_id": "SYN-021", "path": "diseases[0]",
         "quoted_in": ["notes"], "as_of_label": "latest release"},
        {"number_id": "N-SHARE", "description": "Share of cases passing the gate", "case_id": "SYN-030", "path": "share", "quoted_in": ["paper"],
         "as_of_label": "ontology A"},
        {"number_id": "N-SAME", "description": "A number that did not move", "case_id": "SYN-040", "path": "same", "quoted_in": ["README"],
         "as_of_label": "latest release"}]
    return (manifest(["G1", "G2", "G3"], "D4", 0.49), manifest(["G1", "G3", "G2"], "D7", 0.47),
            NumbersRegister.model_validate({"label": "SYNTHETIC register", "entries": entries}))


def numbers_moved() -> str:
    old, new, register = _notes_inputs()
    return notes.render_numbers_moved(old, new, register, {"SYN-014": "data pin", "SYN-021": "data pin", "SYN-030": "code"})


def wording_findings() -> str:
    bad = ("# Notes\nDisease top-1 reached 0.613 on the benchmark.\n\nGene top-1 is 65.8% here and nothing else is said.\n")
    good = ("# Notes\nDisease top-1 is 0.613 (own paper in the index) next to the strict leave-publication-out 0.232.\n"
            "Gene top-1 is 65.8% (overlap rows included) beside the strict figure 30.5%.\n")
    unlabelled = "# Notes\nDisease top-1 is 0.613 and 0.232 is the other figure, with nothing to say which is which.\n"
    release = ("# Release notes\n\n## Added\n- a thing\n\n## Changed\n- a thing\n\n"
               "Research use only, honest.\nData: HPO release B (synthetic) dated 2026-01-01.\n"
               "Another HPO line: 2025-12-31.\n")
    notice = "For research use only. Not for clinical decisions."
    doc = {
        "headline_bad": [vars_of(f) for f in wording.check_headline_pair(bad)],
        "headline_good": [vars_of(f) for f in wording.check_headline_pair(good)],
        "headline_unlabelled": [vars_of(f) for f in wording.check_headline_pair(unlabelled)],
        "release_lint": [vars_of(f) for f in wording.lint_release_notes(release, notice, "release B (synthetic)", "2026-01-01")],
        "release_lint_notice_unset": [vars_of(f) for f in wording.lint_release_notes(release, None, None, None)],
    }
    return _dump(doc)


def vars_of(finding: Any) -> dict[str, Any]:
    return {"code": finding.code, "line": finding.line, "match": finding.match, "detail": finding.detail}


def leakage_gates() -> str:
    complete = LeakageRecord.model_validate(h.record())
    unstratified = LeakageRecord.model_validate(h.unstratified_record())
    accuracy_case = GoldenCase.model_validate(h.case(case_id="SYN-ACC", use="accuracy", leakage_record_id=complete.record_id))
    regression_case = GoldenCase.model_validate(h.case(case_id="SYN-REG"))
    scenarios = {
        "no_records": leakage.leakage_gate([regression_case], []),
        "label_only_record": leakage.leakage_gate([regression_case], [complete]),
        "unstratified_record": leakage.leakage_gate([regression_case], [unstratified]),
        "accuracy_case_without_its_record": leakage.leakage_gate([accuracy_case], [unstratified]),
        "accuracy_case_with_label_only_record": leakage.leakage_gate([accuracy_case], [complete]),
    }
    return _dump({name: {"status": g.status, "reason_code": g.reason_code, "problems": list(g.problems)} for name, g in scenarios.items()})


def golden_comparison() -> str:
    exact = {"genes": ["G1", "G2", "G3"], "score": 0.5}
    near = {"genes": ["G3", "G2", "G1"], "score": 0.5000000004}
    far = {"genes": ["G1", "G2", "G9"], "score": 0.9}
    rules_ = [{"path": "genes[0:3]", "rule": "rank_set", "value": ["G1", "G2", "G3"]}, {"path": "score", "rule": "abs_tol", "value": 0.5, "abs_tol": 1e-9}]
    cases = [h.case(case_id=f"SYN-{n}", expected={"output_hash": "sha256:" + sha256_hex(exact), "fields": rules_}) for n in ("A", "B", "C", "D")]
    manifest = GoldenManifest.model_validate(h.manifest(cases))
    results = golden.compare_manifest(manifest, {"SYN-A": exact, "SYN-B": near, "SYN-C": far})
    diff = golden.golden_diff(results, {"SYN-C": "code"})
    doc = {"results": [_result_doc(r) for r in results], "golden_diff": diff.model_dump()}
    return _dump(doc)


def _result_doc(result: golden.CaseResult) -> dict[str, Any]:
    fields = [{"path": f.path, "rule": f.rule, "ok": f.ok, "reason": f.reason} for f in result.fields]
    return {"case_id": result.case_id, "identical": result.identical, "hash_match": result.hash_match, "within_tolerance_only": result.within_tolerance_only,
            "note": result.note, "fields": fields}


PRODUCERS: dict[str, Callable[[], str]] = {
    "verdict_scenarios.json": verdict_scenarios,
    "release_verdict.json": release_verdict,
    "abstention_messages.txt": abstention_messages,
    "registry_summary.json": registry_summary,
    "numbers_moved.md": numbers_moved,
    "wording_findings.json": wording_findings,
    "leakage_gates.json": leakage_gates,
    "golden_comparison.json": golden_comparison,
}


def digest() -> str:
    """One SHA-256 over every golden artifact, in name order: equal digests mean equal bytes everywhere."""
    whole = hashlib.sha256()
    for name in sorted(PRODUCERS):
        whole.update(name.encode("utf-8") + b"\0" + PRODUCERS[name]().encode("utf-8") + b"\0")
    return whole.hexdigest()


if __name__ == "__main__":
    print(digest())
