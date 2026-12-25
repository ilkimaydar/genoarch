"""A negative test for every validation rule of the typed contract, and the closed vocabularies (SB13 section 2)."""

import copy

import genoarch_translation_ext as T
import pytest
from genoarch_translation_ext import contract as C
from genoarch_translation_ext import vocab as V
from pydantic import ValidationError

from .helpers import example

SHA = "sha256:" + "0" * 64


def good(stage):
    return copy.deepcopy(example().blocks[stage])


def bad(model, data):
    with pytest.raises(ValidationError):
        model.model_validate(data)


def test_every_example_block_validates_and_round_trips_unchanged():
    for key, block in example().blocks.items():
        model = C.BLOCKS[key]
        assert C.dump(model.model_validate(block)) == block


def test_every_model_forbids_extra_fields_so_a_dose_or_contact_field_cannot_appear():
    for key, block in example().blocks.items():
        for forbidden in ("dose", "route", "sequence", "eligibility", "contact", "investigator"):
            data = copy.deepcopy(block)
            data[forbidden] = "x"
            bad(C.BLOCKS[key], data)
    data = good("s15j")
    data["rows"][0]["investigator"] = "x"
    bad(C.S15jOutput, data)


def test_block_rules():
    data = good("s15i")
    data.update({"status": "ABSTAINED", "abstentions": []})
    bad(C.S15iOutput, data)
    data = good("s15i")
    data.update({"status": "SKIPPED", "skipped_reason": None})
    bad(C.S15iOutput, data)
    data = good("s15i")
    data["research_use_only"] = False
    bad(C.S15iOutput, data)
    data = good("s15i")
    data["fixed"] = ["not_a_fixed_id"]
    bad(C.S15iOutput, data)
    data = good("s15i")
    data["abstentions"] = [{"code": "X", "message": "m", "resolves_with": ["not_in_the_closed_list"]}]
    bad(C.S15iOutput, data)
    data = good("s15i")
    data["unverified"] = ["not an unverified flag"]
    bad(C.S15iOutput, data)
    data = good("s15i")
    data["risk_ledger"] = {"guarantee": "stratum"}  # SB13 blocks carry no calibration
    bad(C.S15iOutput, data)


def test_measured_needs_provenance_a_known_label_and_a_resolvable_pointer_shape():
    ok = {"value": 1, "unit": "trials", "prov": ["pin:1"], "label": "derived"}
    C.Measured.model_validate(ok)
    bad(C.Measured, {**ok, "prov": []})
    bad(C.Measured, {**ok, "prov": ["somewhere"]})
    bad(C.Measured, {**ok, "label": "calibrated"})
    bad(C.Measured, {**ok, "extra": 1})


def test_quoted_is_capped_at_500_characters():
    ok = {"text": "x", "source": "s", "retrieved_at": "2026-12-23T00:00:00Z"}
    C.Quoted.model_validate(ok)
    bad(C.Quoted, {**ok, "text": "x" * 501})


def test_ask_rows_obey_the_state_rules():
    ok = {"ask_id": "a_key", "text": "t", "locator": "l", "maps_to": "s09_mechanism", "element": None, "case_state": "gap", "sources": []}
    C.AskRow.model_validate(ok)
    bad(C.AskRow, {**ok, "case_state": "cited"})  # cited needs a source
    bad(C.AskRow, {**ok, "sources": ["pin:1"]})  # only a cited row carries sources
    bad(C.AskRow, {**ok, "maps_to": "outside_platform"})  # outside_platform and its state go together
    bad(C.AskRow, {**ok, "case_state": "outside_platform_scope"})
    bad(C.AskRow, {**ok, "maps_to": "s15i_element"})  # an element is required exactly for s15i_element
    bad(C.AskRow, {**ok, "element": "abnormality"})
    bad(C.AskRow, {**ok, "text": "x" * 201})


def test_document_asks_state_matches_whether_asks_exist():
    data = good("s15h")
    doc = data["pathways"][1]["documents"][0]
    doc["asks_state"] = "not_entered"
    bad(C.S15hOutput, data)
    data = good("s15h")
    doc = data["pathways"][0]["documents"][0]
    doc["asks_state"] = "reviewer_entered"
    bad(C.S15hOutput, data)


def test_pathways_keep_the_fixed_order_with_no_repeat_and_no_other_jurisdiction():
    data = good("s15h")
    data["pathways"].reverse()
    bad(C.S15hOutput, data)
    data = good("s15h")
    data["pathways"].append(copy.deepcopy(data["pathways"][-1]))
    bad(C.S15hOutput, data)
    data = good("s15h")
    data["pathways"][0]["jurisdiction"] = "EU"
    bad(C.S15hOutput, data)
    data = good("s15h")
    data["scope"] = "EU_only"
    bad(C.S15hOutput, data)


def test_element_rows_obey_the_status_rules_and_the_five_in_order():
    data = good("s15i")
    data["elements"][2]["status"] = "source_cited"  # no sources
    bad(C.S15iOutput, data)
    data = good("s15i")
    data["elements"][0]["resolves_with"] = [{"action": "natural_history_data", "quantity": None}]  # cited with an open action
    bad(C.S15iOutput, data)
    data = good("s15i")
    data["elements"][2]["resolves_with"] = []
    bad(C.S15iOutput, data)
    data = good("s15i")
    data["elements"][2].update({"status": "not_assessable", "reason": None})
    bad(C.S15iOutput, data)
    data = good("s15i")
    data["elements"].reverse()
    bad(C.S15iOutput, data)
    data = good("s15i")
    data["elements"].pop()
    bad(C.S15iOutput, data)
    data = good("s15i")
    data["elements"][2]["resolves_with"][0]["action"] = "supported"
    bad(C.S15iOutput, data)


def test_trial_rows_are_ordered_by_id_never_by_a_score_and_the_status_is_closed():
    data = good("s15j")
    data["rows"].reverse()
    bad(C.S15jOutput, data)
    data = good("s15j")
    data["rows"][0]["status"] = "thriving"
    bad(C.S15jOutput, data)
    data = good("s15j")
    data["rows"][0]["nct_id"] = "NCT1"
    bad(C.S15jOutput, data)
    data = good("s15j")
    data["coverage"]["other_registries"] = "searched"
    bad(C.S15jOutput, data)
    data = good("s15j")
    data["rows"][0]["flags"] = ["rising"]
    bad(C.S15jOutput, data)


def test_attempt_rows_obey_the_class_rules():
    data = good("s15k")
    row = data["rows"][0]
    row["stop_classes"] = ["safety", "unknown"]
    bad(C.S15kOutput, data)  # unknown stands alone
    data = good("s15k")
    data["rows"][3]["stop_classes"] = ["safety", "efficacy"]
    bad(C.S15kOutput, data)  # sorted and unique
    data = good("s15k")
    data["rows"][0]["stop_reason"] = None
    bad(C.S15kOutput, data)  # no stated reason means unknown
    data = good("s15k")
    unknown = next(r for r in data["rows"] if r["stop_classes"] == ["unknown"])
    unknown["classified_by"] = "none"
    unknown["stop_classes"] = ["safety"]
    bad(C.S15kOutput, data)  # a class without a classifier
    data = good("s15k")
    data["rows"].reverse()
    bad(C.S15kOutput, data)
    data = good("s15k")
    data["rows"][0]["status"] = "completed"
    bad(C.S15kOutput, data)


def test_claim_audit_rows_fail_exactly_when_there_is_a_reason():
    data = good("s15l")
    data["rows"][0]["result"] = "fail" if data["rows"][0]["result"] == "pass" else "pass"
    bad(C.S15lOutput, data)
    data = good("s15l")
    data["semantic_check"] = "performed"
    bad(C.S15lOutput, data)
    data = good("s15l")
    data["export_gate"] = "closed"
    bad(C.S15lOutput, data)
    data = good("s15l")
    data["rows"][0]["reasons"] = ["SOUNDS_WRONG"]
    bad(C.S15lOutput, data)


def test_export_result_exists_exactly_when_the_export_succeeded():
    ex = example()
    files, block = T.export(ex.case, ex.blocks, T.ExportRequest(run_id="r1", target="tsv", level=1), s09_decision="proceed")
    data = copy.deepcopy(block)
    data["result"] = None
    bad(C.S15mOutput, data)
    data = copy.deepcopy(block)
    data["status"] = "ABSTAINED"
    bad(C.S15mOutput, data)
    data = copy.deepcopy(block)
    data["request"]["target"] = "xlsx"
    bad(C.S15mOutput, data)
    data = copy.deepcopy(block)
    data["result"]["loss_manifest"][0]["what"] = "something_else"
    bad(C.S15mOutput, data)
    data = copy.deepcopy(block)
    data["result"]["sidecar"]["tables"][0]["columns"][0]["name"] = "Bad Name"
    bad(C.S15mOutput, data)


def test_extract_blocks_obey_the_refusal_rules():
    data = good("s15n")
    data["refusal"] = {"reasons": ["ROW_LEVEL"], "detail": []}
    bad(C.S15nOutput, data)  # a refused extract keeps no rows and is ABSTAINED
    data = good("s15n")
    data["rows"] = []
    bad(C.S15nOutput, data)  # an accepted extract has rows
    data = good("s15n")
    data["rows"][0]["category_key"] = "Has Capitals"
    bad(C.S15nOutput, data)
    detail = {"reason": "SMALL_CELL", "locator": "x" * 61}
    bad(C.ExtractDetail, detail)  # a locator is a position, never a cell value
    bad(C.ExtractDetail, {"reason": "OTHER", "locator": "row 1"})


def test_claim_record_and_export_request_shapes():
    ok = {"claim_id": SHA, "origin": "human", "text_sha256": SHA, "numbers": [], "refs": []}
    C.ClaimRecord.model_validate(ok)
    bad(C.ClaimRecord, {**ok, "origin": "robot"})
    bad(C.ClaimRecord, {**ok, "claim_id": "abc"})
    bad(C.ClaimRecord, {**ok, "text": "the sentence itself"})  # only the hash of the text is kept
    bad(C.ClaimRecord, {**ok, "refs": [{"kind": "url", "id": "x"}]})
    C.ExportRequest.model_validate({"run_id": "r", "target": "tsv", "level": 1})
    bad(C.ExportRequest, {"run_id": "r", "target": "tsv", "level": 3})
    bad(C.ExportRequest, {"run_id": "r", "target": "docx", "level": 1})


def test_the_vocabularies_widen_sb12s_values_and_keep_them_first():
    assert V.RESOLVE[: len(V.SB12_RESOLVE)] == V.SB12_RESOLVE and V.FIXED_IDS[: len(V.SB12_FIXED_IDS)] == V.SB12_FIXED_IDS
    assert set(V.RESOLVE) - set(V.SB12_RESOLVE) == {
        "run_upstream_step",
        "reviewer_enter_document_content",
        "provide_claim_records",
        "provide_local_vcf",
        "correct_extract_file",
    }
    assert set(V.FIXED_IDS) - set(V.SB12_FIXED_IDS) == {
        "pathway_note", "mechanism_gap_note", "trial_coverage_note", "stop_reason_note", "claim_audit_note", "export_note", "extract_note",
    }  # fmt: skip
    assert V.ELEMENTS == ("abnormality", "targeted_alteration", "natural_history", "target_engagement", "clinical_outcome")
    assert len(V.PATHWAYS) == 6 and len(set(V.PATHWAYS)) == 6
    assert V.EVIDENCE_ACTIONS[:4] == (
        "functional_evidence_with_direction", "tissue_level_readout_in_patients", "carriers_with_truncating_variants", "curated_mechanism_record",
    )  # fmt: skip
    assert all(
        "diagnos" not in v and "score" not in v and "rank" not in v
        for name in dir(V)
        if name.isupper() and isinstance(getattr(V, name), tuple)
        for v in getattr(V, name)
        if isinstance(v, str)
    )
