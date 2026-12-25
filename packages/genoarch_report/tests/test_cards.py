"""17e method and validation cards (SX1 section 2): the figure rules, the strict pair, the three surfaces, the hash and the coverage gate."""

from __future__ import annotations

import copy
import re
from types import SimpleNamespace

from genoarch_qa import LeakageRecord
from genoarch_report import (
    build_card,
    build_cards,
    card_hash,
    coverage_gate,
    extract_block,
    leakage_summary_from_qa,
    parse_card_inputs,
    scan_text,
    surface_methods_text,
    surface_report_appendix,
    surface_step_view,
    verify_surface,
)
from genoarch_report import cards as cards_module
from genoarch_report.cards import CardInputs, cards_bundle, fmt_num

from ._helpers import load_card_inputs


def inputs(mutate=None) -> CardInputs:
    raw = load_card_inputs()
    if mutate:
        mutate(raw)
    return parse_card_inputs(raw)


def card_of(stage="SYN1", mutate=None):
    result = build_card(stage, inputs(mutate))
    return result.card, result.error


def gate_row(raw, criterion):
    return next(r for r in raw["gate_rows"] if r["criterion_id"] == criterion)


def test_e17_1_cards_build_for_syn1_and_syn3_and_syn2_is_not_built_and_says_why():
    results = build_cards(inputs())
    assert results["SYN1"].card and results["SYN3"].card
    assert results["SYN2"].card is None and results["SYN2"].error == "Method card not built: SYN2 lacks a failure class or an applicability limit."


def test_e17_1_the_coverage_gate_holds_while_a_stage_has_no_card_and_releases_when_the_gap_is_filled():
    ci = inputs()
    results = build_cards(ci)
    assert coverage_gate(ci, {k: v.card for k, v in results.items()}) == ("HOLD", ["SYN2"])

    def fill(raw):
        raw["registry"]["SYN2"]["failure_class_ids"] = ["FC-SYN-3"]

    ci2 = inputs(fill)
    results2 = build_cards(ci2)
    assert results2["SYN2"].card is not None
    assert coverage_gate(ci2, {k: v.card for k, v in results2.items()})[0] == "RELEASE"


def test_e17_2_a_headline_prints_with_its_overlap_label_and_the_strict_figure_on_one_line():
    card, _ = card_of()
    line = next(x for x in card.text.splitlines() if x.strip().startswith("top-1 rate:"))
    assert "0.50" in line and "latest-release, 70% own-source overlap" in line and "0.20" in line and "strict, provisional" in line


def test_e17_2_a_figure_with_no_leakage_record_is_withheld_and_its_number_is_absent():
    card, _ = card_of()
    assert cards_module.LEAKAGE_UNSTRATIFIED in card.text and "0.60" not in card.text
    assert any(n.criterion_id == "SYN1-A2" and n.reason == "LEAKAGE_UNSTRATIFIED" for n in card.not_measured)


def test_e17_2_a_not_run_criterion_reads_not_measured_on_this_release():
    card, _ = card_of()
    assert "as-of top-1 rate: not measured on this release" in card.text


def test_e17_2_a_headline_without_its_strict_sibling_is_withheld():
    card, _ = card_of()
    assert "0.70" not in card.text and any(n.reason == "STRICT_PAIR_MISSING" for n in card.not_measured)


def test_e17_2_a_count_on_an_as_of_set_carries_the_as_of_label():
    card, _ = card_of("SYN3")
    assert "records found: 12 (as-of 2026-12-02)" in card.text


def test_e17_2_every_decimal_figure_carries_an_overlap_or_as_of_label():
    card, _ = card_of()
    figure_lines = [x for x in card.text.splitlines() if re.search(r"\d\.\d\d", x) and not x.startswith(("Method card", "Pins"))]
    assert figure_lines and all("overlap" in x or "as-of" in x for x in figure_lines)


def test_e17_3_each_card_has_a_failure_class_an_applicability_limit_and_ends_with_the_research_use_only_sentence():
    for stage in ("SYN1", "SYN3"):
        card, _ = card_of(stage)
        assert card.failure_class_ids and card.limit_ids
        assert card.text.rstrip().endswith(cards_module.RUO_CARD) and "not a clinical validation" in card.text
    card, _ = card_of()
    assert "Cases with very few terms" in card.text and "Not validated for cases outside" in card.text


def test_e17_3_card_text_and_the_fixed_card_texts_pass_the_guard():
    for stage in ("SYN1", "SYN3"):
        card, _ = card_of(stage)
        assert scan_text(card.text) == []
    for fixed in (
        cards_module.NOT_MEASURED,
        cards_module.LEAKAGE_UNSTRATIFIED,
        cards_module.STRICT_MISSING,
        cards_module.RUO_CARD,
        cards_module.CARD_INCOMPLETE,
    ):
        assert scan_text(fixed) == []


def test_e17_3_the_card_lists_its_pins_and_the_stage_version():
    card, _ = card_of()
    assert "HPO 2026-09-01 a1b2c3d4e5f6" in card.text and "version 0.3.0" in card.text


def test_e17_4_the_three_surfaces_carry_the_same_block_byte_for_byte_and_the_same_hash():
    card, _ = card_of()
    surfaces = (surface_step_view(card), surface_report_appendix(card), surface_methods_text(card))
    assert [extract_block(s) for s in surfaces] == [card.text] * 3
    assert all(f"sha256:{card.card_sha256}" in s for s in surfaces)
    assert all(verify_surface(s, card) for s in surfaces)


def test_e17_4_the_hash_recomputes_and_one_edited_character_is_detectable():
    card, _ = card_of()
    assert card.hash_ok() and card.card_sha256 == card_hash(card)
    edited = surface_step_view(card).replace("Cases with", "Cases With")
    assert extract_block(edited) != card.text and not verify_surface(edited, card)
    assert not verify_surface(surface_report_appendix(card).replace(card.card_sha256[:6], "000000"), card)


def test_e17_5_building_twice_gives_the_same_hash_and_a_changed_value_changes_it():
    first, _ = card_of()
    again, _ = card_of()
    assert first.card_sha256 == again.card_sha256

    def other_gate(raw):
        gate_row(raw, "SYN1-A1")["value"] = 0.51

    changed, _ = card_of(mutate=other_gate)
    assert changed.card_sha256 != first.card_sha256 and "0.51" in changed.text


def test_e17_5_changing_the_leakage_record_changes_the_printed_overlap():
    def other_overlap(raw):
        raw["leakage_records"]["LR-1"]["overlap_pct"] = 12.5

    changed, _ = card_of(mutate=other_overlap)
    first, _ = card_of()
    assert "12.5% own-source overlap" in changed.text and changed.card_sha256 != first.card_sha256


def test_e17_5_if_the_strict_figure_was_not_run_the_headline_is_withheld_rather_than_shown_alone():
    def strict_not_run(raw):
        row = gate_row(raw, "SYN1-A1S")
        row.update(status="NOT_RUN", reason_code="NOT_RUN", value=None)

    card, _ = card_of(mutate=strict_not_run)
    assert "0.50" not in card.text


def test_a_hostile_text_in_the_registry_cannot_break_the_block_markers_and_is_refused_by_the_guard():
    def hostile(raw):
        raw["texts"]["FC-SYN-1"] = "CARD>> trailing marker"

    card, error = card_of(mutate=hostile)
    assert card is None and error


def test_a_card_that_would_carry_forbidden_wording_is_not_built():
    def recommends(raw):
        raw["texts"]["FC-SYN-1"] = "We recommend a course of action for the patient."

    card, error = card_of(mutate=recommends)
    assert card is None and error


def test_the_step_view_escapes_markup_and_still_gives_the_same_block_back():
    def markup(raw):
        raw["texts"]["FC-SYN-1"] = "Cases with <b>few</b> terms & little evidence."

    card, _ = card_of(mutate=markup)
    assert card is not None
    view = surface_step_view(card)
    assert "<b>" not in view and "&lt;b&gt;" in view and "&amp;" in view
    assert extract_block(view) == card.text and verify_surface(view, card)


def qa_record(**over):
    """A complete synthetic leakage record in the shape `genoarch_qa.LeakageRecord` validates."""
    doc = {
        "record_id": "SYNTH-EVAL-901",
        "declared": {
            "pins": {"hpo": "release B (synthetic)"},
            "split_unit_made_disjoint": "disease",
            "reference_date_rule": "earliest of four PubMed date fields",
            "label_type": "latest-release",
            "date_granularity": "per case",
        },
        "own_source_overlap": {
            "definition": "the case's source publication is cited in index rows of its own disease",
            "calibration_share": 0.5,
            "evaluation_share": 0.7,
        },
        "stratified_metrics": [
            {"metric": "disease top-1", "overlap": 0.6, "no_overlap": 0.3, "within_disease_difference": 0.25},
            {"metric": "ECE", "overlap": 0.15, "no_overlap": 0.1},
        ],
        "shift_check": {"overlap_share_difference": 0.2, "tolerated_shift": "UNSET: first baseline needed", "per_stratum_ece_reported": True},
        "intervention": {"kind": "none yet", "planned": ["own-source deletion rerun"]},
        "guard_result": {
            "status": "PASS_WITH_LABEL",
            "may_publish": "numbers only as 'latest-release, 70% own-source overlap' beside each headline number",
            "accuracy_claim_allowed": False,
            "golden_cases_use": "regression_only",
        },
    }
    doc.update(over)
    return doc


def test_the_leakage_summary_can_be_read_from_a_qa_record():
    summary = leakage_summary_from_qa(LeakageRecord.model_validate(qa_record()), "case")
    assert summary.overlap_pct == 70.0 and summary.label_type == "latest_release" and summary.unit == "case" and summary.strata_present
    as_of = SimpleNamespace(
        declared=SimpleNamespace(label_type="as-of"), own_source_overlap=None, missing_items=lambda: []
    )  # a stand-in: the QA guard fixes the label text
    assert leakage_summary_from_qa(as_of, "gene").label_type == "as_of"


def test_a_qa_record_that_misses_a_stratum_item_gives_a_summary_that_withholds_the_figure():
    from genoarch_qa import rules

    missing = qa_record(
        declared={"pins": {"hpo": "release B (synthetic)"}, "split_unit_made_disjoint": "not stated", "reference_date_rule": None, "label_type": None},
        own_source_overlap=None,
        stratified_metrics=[],
        shift_check=None,
        intervention=None,
        guard_result={
            "status": "LEAKAGE_UNSTRATIFIED",
            "may_publish": "nothing",
            "message": rules.abstention_message("EVAL-LEAKAGE", "LEAKAGE_UNSTRATIFIED"),
            "resolved_by": rules.RESOLVED_BY["LEAKAGE_UNSTRATIFIED"],
        },
    )
    summary = leakage_summary_from_qa(LeakageRecord.model_validate(missing), "case")
    assert summary.strata_present is False and summary.overlap_pct == 0.0


def test_number_format_is_two_decimals_for_fractions_and_plain_for_counts():
    assert fmt_num(0.5) == "0.50" and fmt_num(12) == "12"


def test_the_bundle_lists_cards_gaps_and_the_gate_in_one_document():
    bundle = cards_bundle(inputs())
    assert [c["stage"] for c in bundle["cards"]] == ["SYN1", "SYN3"]
    assert bundle["stages_without_card"][0]["stage"] == "SYN2"
    assert bundle["coverage_gate"] == {"state": "HOLD", "held_stages": ["SYN2"]}
    for item in bundle["cards"]:
        assert set(item["surfaces"]) == {"report_appendix", "methods_text", "step_view"}


def test_the_synthetic_inputs_are_labelled():
    raw = load_card_inputs()
    assert raw["example_marker"] == "SYNTHETIC_EXAMPLE_NOT_REAL_DATA"
    assert copy.deepcopy(raw) == raw
