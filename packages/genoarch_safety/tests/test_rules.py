"""The fixed tables and wording (spec sections 4 and 5): kinds, direction split, ordering, templates, dates."""

from __future__ import annotations

import pytest
from genoarch_safety import rules


def test_there_are_21_kinds_and_five_levels_in_the_documented_groups():
    assert len(rules.KINDS) == 21
    by_level: dict[str, set[str]] = {}
    for kind, rule in rules.KINDS.items():
        by_level.setdefault(rule.level, set()).add(kind)
    assert by_level["EV1"] == {"label_boxed", "label_contraindication", "label_change", "rems_submission", "withdrawal"}
    assert by_level["EV2"] == {"trial_stop_safety", "trial_serious_events"}
    assert by_level["EV4"] == {"faers_signal"}
    assert by_level["EV3"] == {
        "lof_constraint",
        "haploinsufficiency",
        "human_lof_disease",
        "triplosensitivity",
        "human_gof_disease",
        "phewas_locus",
        "mendelian_randomisation",
    }
    assert by_level["EV5"] == {"essentiality", "ko_phenotype", "ot_safety_event", "expression_vital", "in_vitro_liability", "class_prior"}


def test_direction_of_each_kind_follows_the_section_4_table():
    for kind in ("lof_constraint", "haploinsufficiency", "human_lof_disease", "essentiality", "ko_phenotype"):
        assert rules.KINDS[kind].applies_to == "decrease"
    for kind in ("triplosensitivity", "human_gof_disease"):
        assert rules.KINDS[kind].applies_to == "increase"
    for kind in ("phewas_locus", "mendelian_randomisation", "ot_safety_event"):
        assert rules.KINDS[kind].applies_to is None  # carried by the record
    assert all(rules.KINDS[k].applies_to == "both" for k in ("label_boxed", "faers_signal", "expression_vital", "trial_stop_safety", "class_prior"))


def test_open_targets_directions():
    assert rules.ot_direction("Inhibition/Decrease/Downregulation") == "decrease"
    assert rules.ot_direction("Activation/Increase/Upregulation") == "increase"
    for unseen in ("", "something unseen", "inhibition", None):
        assert rules.ot_direction(unseen) == "direction_unknown"


FLAGS = [
    {"id": "F01", "kind": "lof_constraint", "applies_to": "decrease", "evidence_level": "EV3"},
    {"id": "F02", "kind": "triplosensitivity", "applies_to": "increase", "evidence_level": "EV3"},
    {"id": "F03", "kind": "faers_signal", "applies_to": "both", "evidence_level": "EV4"},
    {"id": "F04", "kind": "phewas_locus", "applies_to": "direction_unknown", "evidence_level": "EV3"},
]


@pytest.mark.parametrize(
    ("direction", "kept", "moved"),
    [
        ("decrease", ["F01", "F03", "F04"], ["F02"]),
        ("increase", ["F02", "F03", "F04"], ["F01"]),
        ("undetermined", ["F01", "F02", "F03", "F04"], []),
        ("not_applicable", ["F01", "F02", "F03", "F04"], []),
    ],
)
def test_direction_split_moves_only_the_mismatch_and_undetermined_drops_nothing(direction, kept, moved):
    keep, na = rules.split_by_direction(FLAGS, direction)
    assert [f["id"] for f in keep] == kept and [n["id"] for n in na] == moved
    assert all(n["reason"] == "direction_mismatch" and n["subject_direction"] == direction for n in na)


def test_order_is_level_then_id_and_never_by_counts():
    flags = [
        {"id": "F05", "evidence_level": "EV4", "counts": {"reports": 9000}},
        {"id": "F01", "evidence_level": "EV4", "counts": {"reports": 1}},
        {"id": "F03", "evidence_level": "EV1", "counts": {"reports": 0}},
    ]
    assert [f["id"] for f in sorted(flags, key=rules.order_key)] == ["F03", "F01", "F05"]


def test_headline_templates():
    assert rules.headline(0, {}, 3, 4, "GENE_D") == (
        "No liability flags were found in the sources checked (3 of 4 assessed). This does not show that GENE_D is safe. "
        "Sources not assessed are listed under coverage."
    )
    assert rules.headline(5, {"EV5": 3, "EV3": 2}, 3, 4, "X").startswith("5 liability flag(s) from 3 of 4 sources checked (EV3 2, EV5 3).")


def test_gap_message_uses_the_fixed_text_for_codes_and_the_reason_as_written_otherwise():
    assert rules.gap_message("S", "HTTP 503") == "Not assessed: S. HTTP 503. This is a gap in what was checked, not a finding."
    assert "no_historical_release" in rules.gap_message("S", "no_historical_release")
    assert (
        rules.gap_message("ClinGen", "no_clingen_record") == "Not assessed: ClinGen. No record for this gene. This is a gap in what was checked, not a finding."
    )


def test_count_phrase_and_number_words():
    assert rules.count_phrase(1, "model") == "one model" and rules.count_phrase(3, "publication") == "3 publications"


def test_every_licence_class_by_datasource_defaults_to_d():
    assert rules.DATASOURCE_CLASS["gnomad"] == "A" and rules.DATASOURCE_CLASS["gtex"] == "B" and rules.DATASOURCE_CLASS["chembl"] == "C"
    from genoarch_safety.modules import datasource_class

    assert datasource_class("SYNTH:literature_row") == "D" and datasource_class(" GnomAD ") == "A" and datasource_class("toxcast") == "D"


@pytest.mark.parametrize(
    ("text", "ok"),
    [("2026", True), ("2026-09", True), ("2026-09-30", True), ("2026-02-30", False), ("2026-13", False), ("26-09", False), ("2026-9-3", False), ("", False)],
)
def test_record_dates(text, ok):
    assert rules.is_record_date(text) is ok


def test_as_of_uses_the_latest_day_a_partial_date_can_mean():
    assert rules.known_by("2026-09", "2026-09-30") and not rules.known_by("2026-09", "2026-09-29")
    assert rules.known_by("2026", "2026-12-31") and not rules.known_by("2026", "2026-12-30")
    assert rules.known_by("2026-03-30", "2026-03-30") and not rules.known_by("2026-03-31", "2026-03-30")


def test_the_clingen_labels_and_the_shown_not_flagged_scores():
    assert rules.CLINGEN_SCORE_LABEL == {3: "sufficient evidence", 2: "emerging evidence"}
    assert rules.CLINGEN_SHOWN_NOT_FLAGGED == {30: "recessive", 40: "unlikely"}
    assert rules.VIABILITY_CLASSES == ("mortality/aging", "embryo phenotype")


def test_the_vital_panel_v1_lists_the_eleven_organs_of_section_4():
    assert rules.VITAL_PANELS["v1"] == ("heart", "liver", "kidney", "lung", "brain", "pancreas", "spleen", "blood", "adrenal", "gonads", "gut")
