"""Typed contracts: the SL10 examples validate, and every rule id has a test that breaks exactly that rule."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from genoarch_qa import models, rules
from pydantic import ValidationError

from . import _helpers as h

AT = chr(64)  # the e-mail shape of the test inputs is built from pieces so that no file of the repository holds an address (INT02, guard test)


def rule_ids(excinfo: pytest.ExceptionInfo) -> set[str]:
    return {e["type"] for e in excinfo.value.errors()}


def fails(model, doc, rule_id: str) -> None:
    with pytest.raises(ValidationError) as caught:
        model.model_validate(doc)
    assert rule_id in rule_ids(caught), (rule_id, rule_ids(caught))


# ---- the three SL10 example files (the spec directory is needed) -------------------------------------------------------------------------------
@pytest.mark.parametrize(("name", "model"), [("gate_verdict_synthetic.json", models.GateVerdictFile), ("golden_manifest_synthetic.json", models.GoldenManifest),
                                             ("leakage_record_synthetic.json", models.LeakageRecordFile)])
def test_sl10_example_validates(spec_root: Path, name, model):
    model.model_validate(json.loads((spec_root / "SL10_examples" / name).read_text(encoding="utf-8")))


def test_sl10_example_verdicts_follow_the_rules(spec_root: Path):
    data = models.GateVerdictFile.model_validate(json.loads((spec_root / "SL10_examples" / "gate_verdict_synthetic.json").read_text(encoding="utf-8")))
    assert [v.verdict for v in data.verdicts] == ["ABSTAINED_NO_DECISION", "ABSTAINED_NO_DECISION"]
    assert data.verdicts[0].message and "S05-A2" in data.verdicts[0].message and "PIN_DRIFT" in data.verdicts[0].message


# ---- gate rows and verdicts (GV rules) -------------------------------------------------------------------------------------------------------------
def test_valid_row_and_verdict():
    models.GateVerdict.model_validate(h.verdict([h.row()]))


@pytest.mark.parametrize("status", ["NOT_RUN", "BLOCKED"])
def test_gv01_unmeasured_row_needs_a_reason(status):
    doc = h.row(status=status, cls="blocked_allowed")
    del doc["reason_code"]
    fails(models.GateRow, doc, "GV-01")


def test_gv01_measured_row_has_no_reason():
    doc = h.row()
    doc["reason_code"] = "NOT_RUN"
    fails(models.GateRow, doc, "GV-01")


def test_gv02_unmeasured_row_has_no_value():
    doc = h.row(status="NOT_RUN")
    doc["measured"] = 0.4
    fails(models.GateRow, doc, "GV-02")


def test_gv02_measured_row_needs_a_value():
    doc = h.row()
    doc["measured"] = None
    fails(models.GateRow, doc, "GV-02")


@pytest.mark.parametrize(("cls", "status"), [("blocker", "FALLBACK"), ("blocker", "REPORTED"), ("report_only", "PASS"), ("report_only", "FAIL"),
                                             ("fail_closed", "REPORTED"), ("blocked_allowed", "FALLBACK"), ("report_only", "BLOCKED")])
def test_gv03_status_must_fit_the_class(cls, status):
    doc = h.row(cls=cls, status=status)
    if status == "BLOCKED":
        doc["reason_code"] = "LABELS_UNOBTAINABLE"
    fails(models.GateRow, doc, "GV-03")


@pytest.mark.parametrize(("cls", "status"), [("blocker", "PASS"), ("blocker", "FAIL"), ("fail_closed", "FALLBACK"), ("blocked_allowed", "BLOCKED"),
                                             ("report_only", "REPORTED"), ("report_only", "NOT_RUN")])
def test_gv03_legal_pairs_are_accepted(cls, status):
    models.GateRow.model_validate(h.row(cls=cls, status=status))


def test_gv04_blocked_means_labels_unobtainable():
    doc = h.row(cls="blocked_allowed", status="BLOCKED", reason="NOT_RUN")
    fails(models.GateRow, doc, "GV-04")


def test_gv05_criterion_ids_are_distinct():
    fails(models.GateVerdict, h.verdict([h.row(), h.row()]), "GV-05")


def test_gv06_a_verdict_has_rows():
    doc = h.verdict([h.row()])
    doc["rows"] = []
    fails(models.GateVerdict, doc, "GV-06")


@pytest.mark.parametrize("claimed", ["RELEASE", "ABSTAINED_NO_DECISION"])
def test_gv07_a_blocker_fail_cannot_be_released_or_abstained(claimed):
    doc = h.verdict([h.row(status="FAIL")])
    doc["verdict"] = claimed
    fails(models.GateVerdict, doc, "GV-07")


def test_gv07_an_unattributed_golden_change_forces_hold():
    doc = h.verdict([h.row()], unattributed=1)
    assert doc["verdict"] == "HOLD"
    doc["verdict"] = "RELEASE"
    fails(models.GateVerdict, doc, "GV-07")


def test_gv08_the_abstention_message_is_exact():
    doc = h.verdict([h.row(status="NOT_RUN", reason="PIN_DRIFT")])
    doc["message"] = doc["message"].replace("has no valid measurement", "has no measurement")
    fails(models.GateVerdict, doc, "GV-08")


def test_gv08_abstention_needs_resolved_by():
    doc = h.verdict([h.row(status="NOT_RUN")])
    del doc["resolved_by"]
    fails(models.GateVerdict, doc, "GV-08")


def test_gv08_release_carries_no_message():
    doc = h.verdict([h.row()])
    doc["message"] = "Release not decided"
    fails(models.GateVerdict, doc, "GV-08")


def test_gv09_the_three_verdict_rules_are_named():
    doc = {"_label": "x", "verdicts": [h.verdict([h.row()])], "verdict_rules": {"RELEASE": "a", "HOLD": "b"}}
    fails(models.GateVerdictFile, doc, "GV-09")


def test_abstention_message_uses_the_first_abstaining_row():
    rows = [h.row("S01-A1"), h.row("S01-A2", status="NOT_RUN", reason="OWNER_INPUT_MISSING"), h.row("S01-A3", status="NOT_RUN")]
    parsed = models.GateVerdict.model_validate(h.verdict(rows))
    assert parsed.message is not None and "S01-A2" in parsed.message and "OWNER_INPUT_MISSING" in parsed.message


def test_exact_sl10_message_text():
    parsed = models.GateVerdict.model_validate(h.verdict([h.row("S05-A2", cls="fail_closed", status="NOT_RUN", reason="PIN_DRIFT")]))
    assert parsed.message == ("Release not decided: criterion S05-A2 has no valid measurement on this candidate (PIN_DRIFT). "
                              "No release was declared and the previous release stays current. This is not a test failure.")


@pytest.mark.parametrize("alpha", [0.0, 1.0, -0.1, 1.5])
def test_alpha_is_a_probability(alpha):
    with pytest.raises(ValidationError):
        models.GateRow.model_validate(h.row(alpha=alpha))


def test_unknown_fields_are_refused():
    doc = h.row()
    doc["extra"] = 1
    with pytest.raises(ValidationError):
        models.GateRow.model_validate(doc)


def test_free_text_that_looks_like_an_email_is_refused():
    with pytest.raises(ValidationError):
        models.GateRow.model_validate(h.row(note="mail someone at person" + AT + "example.org"))


def test_validation_errors_do_not_echo_input():
    with pytest.raises(ValidationError) as caught:
        models.GateRow.model_validate(h.row(note="mail someone at person" + AT + "example.org"))
    assert "person" + AT + "example.org" not in str(caught.value)


# ---- golden cases and manifests (GC rules) ---------------------------------------------------------------------------------------------------------
def test_valid_cases():
    for doc in (h.case(), h.t2_case(), h.t3_case()):
        models.GoldenCase.model_validate(doc)
    models.GoldenManifest.model_validate(h.manifest([h.case(), h.t2_case(), h.t3_case()]))


@pytest.mark.parametrize("change", [{"synthetic": False}, {"input_ref": None}, {"source_ref": {"resource": "phenopacket_store", "tag": "0.1.27", "id": "x",
                                                                                                "sha256": "SYNTHETIC-X"}}])
def test_gc01_t1_is_invented(change):
    fails(models.GoldenCase, h.case(**change), "GC-01")


def test_gc01_t2_needs_a_source_ref():
    doc = h.t2_case()
    del doc["source_ref"]
    fails(models.GoldenCase, doc, "GC-01")


def test_gc02_t3_needs_asof_and_replay():
    fails(models.GoldenCase, h.t3_case(asof=None), "GC-02")
    doc = h.t3_case()
    del doc["replay"]
    fails(models.GoldenCase, doc, "GC-02")


def test_gc02_only_t3_has_a_replay():
    fails(models.GoldenCase, h.t2_case(replay={"runs": 2, "must_match": "output_hash"}), "GC-02")


def test_gc03_expected_needs_a_hash_or_a_field():
    fails(models.GoldenCase, h.case(expected={"fields": []}), "GC-03")


@pytest.mark.parametrize("field", [{"path": "x", "rule": "abs_tol", "value": 0.5}, {"path": "x", "rule": "abs_tol", "value": "a", "abs_tol": 0.1},
                                   {"path": "x", "rule": "abs_tol", "value": 0.5, "abs_tol": -1.0}, {"path": "x", "rule": "exact", "value": 1, "abs_tol": 0.1},
                                   {"path": "x", "rule": "rank_set", "value": ["a", "a"]}, {"path": "x", "rule": "rank_set", "value": "ab"},
                                   {"path": "x", "rule": "abs_tol", "value": True, "abs_tol": 0.1}])
def test_gc04_field_rule_shapes(field):
    with pytest.raises(ValidationError):
        models.FieldRule.model_validate(field)


def test_gc04_rule_id_is_reported():
    fails(models.FieldRule, {"path": "x", "rule": "exact", "value": 1, "abs_tol": 0.1}, "GC-04")


def test_gc05_accuracy_use_needs_a_leakage_record():
    fails(models.GoldenCase, h.case(use="accuracy"), "GC-05")
    models.GoldenCase.model_validate(h.case(use="accuracy", leakage_record_id="SYNTH-EVAL-001"))


@pytest.mark.parametrize("klass", ["C", "D"])
def test_gc06_class_c_and_d_store_no_values(klass):
    fails(models.GoldenCase, h.case(licence_class=klass), "GC-06")
    models.GoldenCase.model_validate(h.case(licence_class=klass, expected={"output_hash": "SYNTHETIC-HASH-0009"}))


def test_gc07_real_cases_carry_full_hashes():
    fails(models.GoldenCase, h.t2_case(synthetic=False), "GC-07")
    full = "ab" * 32
    models.GoldenCase.model_validate(h.t2_case(synthetic=False, expected={"output_hash": full},
                                                source_ref={"resource": "phenopacket_store", "tag": "0.1.27", "id": "x", "sha256": "sha256:" + full}))


def test_gc08_free_text_is_screened():
    fails(models.GoldenCase, h.case(note="reach me at someone" + AT + "example.org"), "GC-08")
    fails(models.GoldenCase, h.case(input_ref="patient 123-45-6789"), "GC-08")


def test_gc09_field_paths_are_distinct():
    fields = [{"path": "a", "rule": "exact", "value": 1}, {"path": "a", "rule": "exact", "value": 2}]
    fails(models.GoldenCase, h.case(expected={"fields": fields}), "GC-09")


def test_gc10_case_ids_are_distinct():
    fails(models.GoldenManifest, h.manifest([h.case(), h.case()]), "GC-10")


def test_gc11_the_abstention_map_has_unique_keys_and_known_reasons():
    entry = {"stage": "S11", "stage_code": "X_CODE", "a10_reason": "no_evidence_found"}
    fails(models.GoldenManifest, h.manifest(abstention_code_map=[entry, entry]), "GC-11")
    fails(models.GoldenManifest, h.manifest(abstention_code_map=[{**entry, "a10_reason": "made_up"}]), "GC-11")


def test_gc11_proposed_reasons_are_allowed():
    entry = {"stage": "S09", "stage_code": "X_CONFLICT", "a10_reason": "evidence_conflict"}
    models.GoldenManifest.model_validate(h.manifest(abstention_code_map=[entry]))


def test_gc12_one_tag_per_resource():
    other = h.t2_case(case_id="T2-SYN-0002", source_ref={"resource": "phenopacket_store", "tag": "0.1.26", "id": "x", "sha256": "SYNTHETIC-Y"})
    fails(models.GoldenManifest, h.manifest([h.t2_case(), other]), "GC-12")


@pytest.mark.parametrize("path", ["", "a..b", "a[", "a[-1]", "a[3:1]", "a[1:2].b", "1a", "a b", "a[0:3][1]"])
def test_gc13_paths_follow_the_grammar(path):
    with pytest.raises(ValidationError):
        models.FieldRule.model_validate({"path": path, "rule": "exact", "value": 1})


@pytest.mark.parametrize("path", ["a", "a.b", "a[0]", "a[0].b[2]", "genes[0:3]", "x.y.z[10:20]"])
def test_gc13_good_paths(path):
    models.FieldRule.model_validate({"path": path, "rule": "exact", "value": 1})


def test_all_rule_ids_have_wording():
    assert set(models.QA_RULES) >= {f"GC-{n:02d}" for n in range(1, 14)} | {f"GV-{n:02d}" for n in range(1, 10)} | {f"LK-{n:02d}" for n in range(1, 6)}
    assert all(len(text) > 20 for text in models.QA_RULES.values())


def test_rules_module_matches_models_on_legal_statuses():
    assert rules.LEGAL_STATUSES["report_only"] == {"REPORTED", "NOT_RUN"}


# ---- leakage records (LK rules) ----------------------------------------------------------------------------------------------------------------------
def test_valid_records():
    models.LeakageRecord.model_validate(h.record())
    models.LeakageRecord.model_validate(h.unstratified_record())


def test_lk01_record_ids_are_distinct():
    fails(models.LeakageRecordFile, {"_label": "x", "records": [h.record(), h.record()]}, "LK-01")


def test_lk02_the_shift_difference_is_evaluation_minus_calibration():
    doc = h.record()
    doc["shift_check"]["overlap_share_difference"] = 0.3
    fails(models.LeakageRecord, doc, "LK-02")


def test_lk03_per_stratum_ece_needs_an_ece_metric():
    doc = h.record()
    doc["stratified_metrics"] = [doc["stratified_metrics"][0]]
    fails(models.LeakageRecord, doc, "LK-03")


def test_lk04_the_guard_result_must_follow_from_the_record():
    doc = h.record()
    doc["guard_result"]["accuracy_claim_allowed"] = True
    fails(models.LeakageRecord, doc, "LK-04")


def test_lk04_a_complete_record_cannot_claim_unstratified():
    doc = h.record()
    doc["guard_result"] = h.unstratified_record()["guard_result"]
    fails(models.LeakageRecord, doc, "LK-04")


def test_lk05_the_unstratified_message_is_exact():
    doc = h.unstratified_record()
    doc["guard_result"]["message"] = "Release not decided."
    fails(models.LeakageRecord, doc, "LK-05")


def _drop_metrics(d):
    d.update(stratified_metrics=[])
    d["shift_check"]["per_stratum_ece_reported"] = False


@pytest.mark.parametrize("edit", [
    lambda d: d["declared"].update(reference_date_rule=None), lambda d: d["declared"].update(label_type=None),
    lambda d: d["declared"].update(split_unit_made_disjoint="not stated"), lambda d: d["declared"].update(date_granularity=None),
    lambda d: d.update(own_source_overlap=None, shift_check=None), _drop_metrics,
    lambda d: d["stratified_metrics"][0].update(within_disease_difference=None),
    lambda d: d["shift_check"].update(per_stratum_ece_reported=False)])
def test_every_missing_item_makes_the_record_unstratified(edit):
    assert models.LeakageRecord.model_validate(h.record()).missing_items() == []
    doc = h.record()
    edit(doc)
    doc["guard_result"] = h.unstratified_record()["guard_result"]
    parsed = models.LeakageRecord.model_validate(doc)
    assert parsed.missing_items() != []
    assert parsed.computed_guard().status == "LEAKAGE_UNSTRATIFIED"


def test_an_intervention_allows_an_accuracy_claim():
    doc = h.record()
    doc["intervention"] = {"kind": "own_source_deletion", "planned": []}
    doc["guard_result"] = {"status": "PASS", "may_publish": "numbers with the overlap strata and the own_source_deletion result beside each headline number",
                           "accuracy_claim_allowed": True, "golden_cases_use": "accuracy"}
    parsed = models.LeakageRecord.model_validate(doc)
    assert parsed.guard_result.accuracy_claim_allowed is True


def test_a_claim_without_an_intervention_is_refused():
    doc = h.record()
    doc["guard_result"].update(status="PASS", accuracy_claim_allowed=True, golden_cases_use="accuracy")
    fails(models.LeakageRecord, doc, "LK-04")


def test_the_label_text_uses_the_evaluation_share():
    doc = h.record()
    doc["own_source_overlap"]["evaluation_share"] = 0.795
    doc["shift_check"]["overlap_share_difference"] = 0.295
    doc["guard_result"]["may_publish"] = "numbers only as 'latest-release, 79.5% own-source overlap' beside each headline number"
    models.LeakageRecord.model_validate(doc)
