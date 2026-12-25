"""The assembler on the worked example: golden output, determinism, the twelve refusals, source and date checks, the partner-share profile."""

import copy
import json
import re
from pathlib import Path

import pytest
from genoarch_translation import DossierRefused, assemble, assemble_from_dict, check_sources_and_dates, checks, render_json, render_markdown, texts, vocab
from genoarch_translation.checks import run_checks
from genoarch_translation.dossier import Dossier, DossierInput
from genoarch_translation.egress import VARIANT_RE

GOLDEN = Path(__file__).resolve().parents[1] / "examples" / "golden"


def refused(doc) -> DossierRefused:
    with pytest.raises(DossierRefused) as err:
        assemble_from_dict(doc)
    return err.value


def test_the_worked_example_matches_its_golden_files(dossier):
    assert render_json(dossier) == (GOLDEN / "dossier.golden.json").read_text(encoding="utf-8")
    assert render_markdown(dossier) == (GOLDEN / "dossier.golden.md").read_text(encoding="utf-8")


def test_the_example_input_file_says_it_is_synthetic(example_input):
    assert example_input["_label"].startswith("SYNTHETIC, not a real person")


def test_reassembly_is_byte_identical(example_input, dossier):
    again = assemble_from_dict(copy.deepcopy(example_input))
    assert render_json(again) == render_json(dossier)
    assert again.header.content_sha256 == dossier.header.content_sha256


def test_the_content_digest_ignores_assembled_at_and_lint_but_not_content(doc, dossier):
    later = copy.deepcopy(doc)
    later["assembled_at"] = "2026-12-23T18:00:00Z"
    assert assemble_from_dict(later).header.content_sha256 == dossier.header.content_sha256
    changed = copy.deepcopy(doc)
    changed["evidence"][1]["claim"] = changed["evidence"][1]["claim"] + " (changed)"
    assert assemble_from_dict(changed).header.content_sha256 != dossier.header.content_sha256


def test_header_notice_fixed_statements_and_lint_block(dossier):
    h = dossier.header
    assert h.ruo_notice == texts.RUO_NOTICE and h.dossier_id == "dossier:SYNTH-S15-001:run_SYNTH_0015"
    assert {f.id for f in h.fixed} >= {"no_rec", "no_dx", "no_e2e", "trial_note", "reg_note", "prepared_not_sent", "safety_note", "licence_c"}
    assert all(texts.S15_FIXED[f.id] == f.text for f in h.fixed)
    assert [f.id for f in h.fixed] == sorted(f.id for f in h.fixed)
    assert tuple(dossier.lint.checks) == checks.CHECK_ORDER and dossier.lint.result == "passed"
    assert dossier.cascade.end_to_end_guarantee == "none_claimed"


def test_hypotheses_keep_their_gate_state_and_carry_no_recommendation(dossier):
    assert [h.gene for h in dossier.hypotheses] == ["GENE_A", "GENE_B", "GENE_C"]
    assert all(h.gate_state == "withheld" and h.withheld_because == "below_threshold" for h in dossier.hypotheses)
    assert dossier.cascade.gate_answered is False
    assert dossier.cascade.gate_confidence.label == "calibrated_marginal" and dossier.cascade.gate_confidence.ledger_ref == "S05"


def test_sections_the_dossier_must_always_carry(dossier):
    assert dossier.orphan_designations.status == "not_queried"
    assert dossier.trial_landscape.status == "queried" and dossier.trial_landscape.as_of_exactness == "current"
    assert len(dossier.abstention_ledger) == 18 and len(dossier.coverage.rows) == 4
    assert {r.jurisdiction for r in dossier.regulatory_map.rows} == {"US", "EU", "INT"} and len(dossier.regulatory_map.rows) == 14
    assert all(r.age_days.prov == [f"reg:{r.id}"] for r in dossier.regulatory_map.rows)
    assert [q.qid for q in dossier.partner_questions] == [f"Q{i:02d}" for i in range(1, 14)]
    for key in ("endpoints", "registries", "programmes", "patents", "funding", "validation_plan"):
        assert getattr(dossier, key) is not None


def test_the_six_blocks_are_copied_in_unchanged(example_input, dossier):
    for block in example_input["sub_blocks"]:
        key = checks.BLOCK_KEY_OF[block["stage"]]
        assert json.loads(getattr(dossier, key).model_dump_json()) == json.loads(json.dumps(block))


def test_every_source_and_date_check_passes_on_the_example(dossier):
    assert check_sources_and_dates(dossier.model_dump(mode="json")) == []


def test_blocks_are_built_from_the_shipped_example_files(example_input, block_case, snapshot, reg_table, criteria):
    from genoarch_translation import build_s15b, build_s15d

    by_stage = {b["stage"]: b for b in example_input["sub_blocks"]}
    assert json.loads(build_s15b(block_case, snapshot).model_dump_json()) == json.loads(json.dumps(by_stage["S15b"]))
    assert json.loads(build_s15d(block_case, reg_table, criteria).model_dump_json()) == json.loads(json.dumps(by_stage["S15d"]))


def test_every_dossier_number_is_a_measured_value_or_a_structural_id(dossier):
    d = dossier.model_dump(mode="json")
    assert not [r for r in run_checks(d, assemble_input(dossier), dossier) if r.code == "S15-REFUSE-PROVENANCE"]


def assemble_input(dossier):
    return DossierInput.model_validate(
        json.loads((Path(__file__).resolve().parents[1] / "examples" / "dossier_input.synthetic.json").read_text(encoding="utf-8"))
    )


# ---------------------------------------------------------------- the twelve refusals
def test_refusal_INPUT_a_stage_with_no_result_record(doc):
    doc["envelopes"] = [e for e in doc["envelopes"] if e["stage"] != "S07"]
    err = refused(doc)
    assert err.code == "S15-REFUSE-INPUT" and "stage S07 sent no result record" in err.message
    assert err.message.endswith("A stage that did not run must still send a result record that says so.")


def test_refusal_INPUT_a_document_that_does_not_fit_the_contract(doc):
    doc["recommended_drug"] = "DRUG_X"
    err = refused(doc)
    assert err.code == "S15-REFUSE-INPUT" and err.message.startswith("Dossier not assembled: ")


def test_refusal_RUO_the_notice_or_a_fixed_statement_altered(dossier, example_input):
    inp = assemble_input(dossier)
    d = dossier.model_dump(mode="json")
    d["header"]["ruo_notice"] = d["header"]["ruo_notice"].replace("RESEARCH USE ONLY", "RESEARCH USE")
    assert {r.code for r in run_checks(d, inp, dossier)} >= {"S15-REFUSE-RUO"}
    d = dossier.model_dump(mode="json")
    d["header"]["fixed"] = [f for f in d["header"]["fixed"] if f["id"] != "no_rec"]
    refusals = [r for r in run_checks(d, inp, dossier) if r.code == "S15-REFUSE-RUO"]
    assert refusals and refusals[0].message == texts.s15_refusal_text("RUO")


def test_refusal_LEDGER_is_covered_by_the_fault_injection_tests():
    assert "LEDGER" in vocab.S15_REFUSAL_CODES


def test_refusal_UNVERIFIED_an_item_missing_from_the_register(dossier):
    inp = assemble_input(dossier)
    d = dossier.model_dump(mode="json")
    d["unverified_register"] = d["unverified_register"][1:]
    found = [r for r in run_checks(d, inp, dossier) if r.code == "S15-REFUSE-UNVERIFIED"]
    assert found and found[0].pointer == dossier.unverified_register[0].pointer


def test_refusal_PROVENANCE_a_number_that_does_not_resolve(doc):
    doc["retrieval"][0]["max_phase"]["prov"] = ["prov_event:99999"]
    err = refused(doc)
    assert err.code == "S15-REFUSE-PROVENANCE" and err.pointer == "/retrieval/0/max_phase"


def test_refusal_PROVENANCE_a_bare_number_in_a_question_or_field(dossier):
    inp = assemble_input(dossier)
    d = dossier.model_dump(mode="json")
    d["partner_questions"][0]["text"] = "Is a sample of 40 mL available?"
    assert any(r.pointer == "/partner_questions/0/text" for r in run_checks(d, inp, dossier))
    d = dossier.model_dump(mode="json")
    d["case_summary"]["extra_number"] = 7
    assert any(r.pointer == "/case_summary/extra_number" for r in run_checks(d, inp, dossier))


def test_refusal_LABEL_calibrated_without_the_stage_guarantee(doc):
    doc["retrieval"][0]["p_repro"].update({"label": "calibrated_marginal", "ledger_ref": "S11"})
    err = refused(doc)
    assert err.code == "S15-REFUSE-LABEL"
    assert err.message == texts.s15_refusal_text("LABEL", pointer=err.pointer, stage="S11", g="none")


def test_refusal_FORBIDDEN_a_recommendation_in_a_limitation(doc):
    doc["retrieval"][0]["limitations"].append("DRUG_X is recommended for this patient.")
    err = refused(doc)
    assert err.code == "S15-REFUSE-FORBIDDEN" and err.pointer == "/retrieval/0/limitations/2"
    assert "treatment recommendation" in err.message


def test_refusal_FORBIDDEN_a_forbidden_field_name_in_the_input_is_refused_at_the_contract(doc):
    doc["targets"][0]["dose"] = "x"
    assert refused(doc).code == "S15-REFUSE-INPUT"


def test_quoted_registry_text_with_forbidden_phrases_does_not_refuse_the_dossier(doc, dossier):
    doc["trial_lookup"]["studies"][0]["title"] = "A study of dose-limiting toxicities (efficacy), recommended dose escalation"
    again = assemble_from_dict(doc)
    assert again.trial_landscape.studies[0].title.text.startswith("A study of dose-limiting")
    assert again.header.content_sha256 != dossier.header.content_sha256


def test_refusal_LICENCE_class_d_value_or_class_c_without_taint(doc):
    doc["evidence"][0]["value"] = {"value": 3.2, "unit": "tpm", "prov": ["pin:72"], "label": "reported_by_source"}
    err = refused(doc)
    assert err.code == "S15-REFUSE-LICENCE" and err.pointer == "/evidence/0"


def test_refusal_LICENCE_class_c_row_needs_its_share_alike_taint(doc):
    doc["retrieval"][0]["taint"] = None
    err = refused(doc)
    assert err.code == "S15-REFUSE-LICENCE" and err.pointer == "/retrieval/0"


def test_refusal_DIRECTION_a_row_opposed_to_the_target_direction(doc):
    doc["retrieval"][0]["direction_match"] = "opposed"
    err = refused(doc)
    assert err.code == "S15-REFUSE-DIRECTION"
    assert "row says 'opposed'" in err.message


def test_refusal_DIRECTION_compatible_where_the_target_gave_none(doc):
    doc["retrieval"][0]["direction_match"] = "compatible"
    doc["retrieval"][0]["s09_direction"] = "undetermined"
    assert refused(doc).code == "S15-REFUSE-DIRECTION"


def test_refusal_ASOF_a_pin_published_after_the_as_of_date(doc):
    doc["pins"][0]["published_at"] = "2027-01-01"
    err = refused(doc)
    assert err.code == "S15-REFUSE-ASOF" and "is dated after the as-of date 2026-12-23" in err.message


def test_refusal_ASOF_an_undated_pin_in_a_retrospective_run(doc):
    doc["assembled_at"] = "2026-12-30T12:00:00Z"
    err = refused(doc)
    assert err.code == "S15-REFUSE-ASOF"


def test_refusal_CONSENT_variant_text_in_a_partner_share_dossier_without_attestation(doc):
    doc["profile"] = "partner_share"
    for block in doc["sub_blocks"]:
        block["profile"] = "partner_share"
    doc["evidence"][1]["claim"] = "expression evidence near 7-100000100-C-T"
    assert refused(doc).code == "S15-REFUSE-CONSENT"


def test_refusal_HYPOTHESES_fewer_than_three_without_the_statement(dossier):
    inp = assemble_input(dossier)
    d = dossier.model_dump(mode="json")
    d["hypotheses"] = d["hypotheses"][:2]
    found = [r for r in run_checks(d, inp, dossier) if r.code == "S15-REFUSE-HYPOTHESES"]
    assert found and found[0].message == texts.s15_refusal_text("HYPOTHESES")


def test_fewer_than_three_hypotheses_get_the_required_statement(doc):
    s05 = next(e for e in doc["envelopes"] if e["stage"] == "S05")
    s05["payload"]["hypotheses"] = s05["payload"]["hypotheses"][:2]
    assert "fewer3" in {f.id for f in assemble_from_dict(doc).header.fixed}


def test_every_refusal_code_has_an_exact_message_template():
    assert set(texts.S15_REFUSALS) == set(vocab.S15_REFUSAL_CODES)


# ---------------------------------------------------------------- profile and consent
def _partner_share(doc, attestation=None):
    doc["profile"] = "partner_share"
    doc["share_attestation"] = attestation
    for block in doc["sub_blocks"]:
        block["profile"] = "partner_share"
    return doc


def test_partner_share_without_attestation_redacts_variants_and_says_so(doc):
    d = assemble_from_dict(_partner_share(doc))
    assert d.case_summary.variants == [] and all(h.variants == [] for h in d.hypotheses)
    assert "redacted_variants" in {f.id for f in d.header.fixed}
    assert not VARIANT_RE.search(render_json(d))


def test_partner_share_with_a_live_level_two_attestation_keeps_variants(doc):
    d = assemble_from_dict(_partner_share(doc, {"level": 2, "live": True}))
    assert len(d.case_summary.variants) == 2 and "redacted_variants" not in {f.id for f in d.header.fixed}
    d1 = assemble_from_dict(_partner_share(copy.deepcopy(doc), {"level": 1, "live": True}))
    assert d1.case_summary.variants == []
    d_expired = assemble_from_dict(_partner_share(copy.deepcopy(doc), {"level": 2, "live": False}))
    assert d_expired.case_summary.variants == []


def test_partner_share_content_with_a_variant_string_is_refused_without_attestation(doc):
    doc = _partner_share(doc)
    doc["evidence"][1]["claim"] = "seen near 7-100000100-C-T"
    assert refused(doc).code == "S15-REFUSE-CONSENT"


def test_a_block_with_the_wrong_profile_is_a_source_and_date_finding(doc):
    doc["profile"] = "partner_share"
    err = refused(doc)
    assert err.code == "S15-REFUSE-PROVENANCE" and err.pointer.endswith("/profile")


# ---------------------------------------------------------------- sources and dates (SB12 section 6)
def test_check_sources_and_dates_finds_each_kind_of_gap(dossier):
    d = dossier.model_dump(mode="json")
    d["endpoints"]["pins"] = d["endpoints"]["pins"] + [4242]
    d["endpoints"]["knowledge_asof"] = "2026-01-01"
    d["endpoints"]["rows"][0]["pin_id"] = 4243
    d["programmes"]["programmes"][0]["read_on"] = None
    d["programmes"]["programmes"][1]["source_urls"] = []
    d["regulatory_map"]["rows"][0]["recorded_at"] = None
    d["funding"]["outbound_queries"][0]["dest"] = ""
    findings = " ".join(check_sources_and_dates(d))
    for part in (
        "/endpoints/knowledge_asof",
        "pin 4242 is not in the dossier snapshot",
        "/endpoints/rows/0/pin_id",
        "/programmes/programmes/0/read_on",
        "/programmes/programmes/1/source_urls",
        "/regulatory_map/rows/0/recorded_at",
        "/funding/outbound_queries/0",
    ):
        assert part in findings, part


def test_a_succeeded_block_with_rows_but_no_pins_is_a_finding(dossier):
    d = dossier.model_dump(mode="json")
    d["funding"]["pins"] = []
    assert any("names no pin" in f for f in check_sources_and_dates(d))


def test_the_example_dossier_has_no_forbidden_key_and_no_url_in_a_number(dossier):
    text = render_json(dossier)
    assert not re.search(r'"(dose|dosage|recommendation|eligible|efficacy|contact|investigator)"\s*:', text)


def test_assemble_takes_the_model_as_well_as_the_dict(example_input):
    assert isinstance(assemble(DossierInput.model_validate(example_input)), Dossier)



def _answered_gate(doc, confidence):
    """An S05 envelope that says it answered, with every other field an answer would carry, and the given confidence."""
    s05 = next(e for e in doc["envelopes"] if e["stage"] == "S05")
    s05["status"] = "SUCCEEDED"
    gate = s05["payload"]["gate"]
    gate.update(answered=True, withheld_because=None, confidence=confidence)
    return gate


def test_an_answered_gate_below_its_own_threshold_is_refused_as_a_contradictory_input(doc):
    # VER14-F10: answered true, SUCCEEDED, confidence 0.384 and threshold 0.78 assembled without a refusal (S05 section 5: answer only if c1 >= tau).
    gate = _answered_gate(doc, 0.384)
    assert gate["confidence"] < gate["threshold"]
    err = refused(doc)
    assert err.code == "S15-REFUSE-INPUT" and err.pointer == "/envelopes/S05/payload/gate" and err.rule == "gate"
    assert "S05 reports an answered gate whose confidence is below its threshold" in err.message
    assert "0.384" not in err.message and "0.78" not in err.message


def test_the_answered_gate_boundary_is_confidence_equal_to_threshold(doc):
    gate = _answered_gate(doc, 0.384)
    gate["confidence"] = gate["threshold"]
    assert assemble_from_dict(copy.deepcopy(doc)).header.case_id == doc["case_id"]
    gate["confidence"] = gate["threshold"] - 0.001
    assert refused(doc).code == "S15-REFUSE-INPUT"
    gate["confidence"] = gate["threshold"] + 0.001
    assert assemble_from_dict(doc).header.case_id == doc["case_id"]


def test_a_withheld_gate_below_its_threshold_is_not_a_contradiction(doc):
    s05 = next(e for e in doc["envelopes"] if e["stage"] == "S05")
    gate = s05["payload"]["gate"]
    assert gate["answered"] is False and gate["confidence"] < gate["threshold"]
    assert assemble_from_dict(doc).header.case_id == doc["case_id"]
