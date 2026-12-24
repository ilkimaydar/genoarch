import copy
from pathlib import Path

import pytest
from genoarch_schema import intake as intake_module
from genoarch_schema.canonical import canonical_json
from genoarch_schema.case import CaseSpec
from genoarch_schema.intake import (
    DEFAULT_CONFIG,
    MESSAGES,
    RULES,
    RULESET_VERSION,
    CaseIntake,
    PriorVariant,
    TriageConfig,
    completeness_triage,
    triage_raw,
)
from pydantic import ValidationError

from ._triage_cases import ABSENT, BAD, BASE_CASE, BASE_INTAKE, CASES, PRESENT, V01, make, row_of, terms, with_vus


def run(mutation=lambda c, i: None, **kwargs):
    case, intake = make(mutation)
    return completeness_triage(CaseSpec.model_validate(case), CaseIntake.model_validate(intake), **kwargs)


def flagged(result):
    return {(x.rule, x.subject) for x in result.checklist if x.status in {"MISSING", "ATTESTED_UNVERIFIED"}}


@pytest.mark.parametrize("name", sorted(CASES))
def test_each_s19_rule_case_gives_the_expected_verdict_and_flags(name):
    mutation, verdict, expected = CASES[name]
    result = run(mutation)
    assert result.verdict == verdict
    assert flagged(result) == expected


@pytest.mark.parametrize("name", sorted(BAD))
def test_schema_failures_hold_with_field_paths_only(name):
    mutation, path, secret = BAD[name]
    case, intake = make(mutation)
    result = triage_raw(case, intake)
    assert result.verdict == "HOLD" and result.abstention.code == "HOLD_SCHEMA"
    assert path in result.abstention.fields
    assert secret not in result.model_dump_json()
    assert (result.case_id, result.spec_hash, result.intake_hash) == (None, None, None)
    assert result.checklist == result.requests == result.ledger == []


def test_the_rule_table_has_the_twenty_rules_with_the_severities_of_s19_section_4_1():
    assert sorted(RULES) == [f"R{n:02d}" for n in range(1, 21)]
    severity = {rule: row[1] for rule, row in RULES.items()}
    assert {r for r, s in severity.items() if s == "BLOCKING"} == {"R01", "R02"}
    assert {r for r, s in severity.items() if s == "LIMITING"} == {"R03", "R04", "R05", "R07", "R08", "R09", "R10", "R12", "R14", "R15", "R19"}
    assert {r for r, s in severity.items() if s == "ADVISORY"} == {"R06", "R11", "R13", "R16", "R17", "R18", "R20"}


def test_a_clean_base_case_is_ready_with_no_requests_and_no_abstention():
    result = run()
    assert (result.verdict, result.abstention, result.requests) == ("READY", None, [])
    assert result.calibration == "NOT_CALIBRATED_V0" and result.ruleset_version == RULESET_VERSION == "S19-rules-0.1"
    assert result.intake_supplied is True and result.case_id == "case_synth00001" and result.f1_case_ref == "SYNTH-BASE-0001"


def test_r13_assembly_gap_is_limiting_but_origin_gap_is_advisory():
    limiting = run(CASES["R13_assembly_unknown"][0])
    advisory = run(CASES["R13_origin_unknown"][0])
    assert [(i.code, i.severity) for i in limiting.checklist if i.rule == "R13"] == [("PRIOR_VARIANT_ASSEMBLY_UNKNOWN", "LIMITING")]
    assert [(i.code, i.severity) for i in advisory.checklist if i.rule == "R13"] == [("PRIOR_VARIANT_DETAIL_GAP", "ADVISORY")]


def test_r06_codes_distinguish_unknown_from_old():
    assert [i.code for i in run(CASES["R06_review_unknown"][0]).checklist if i.rule == "R06"] == ["PHENOTYPE_REVIEW_YEAR_UNKNOWN"]
    assert [i.code for i in run(CASES["R06_review_old"][0]).checklist if i.rule == "R06"] == ["PHENOTYPE_REVIEW_OLD"]


# ---- fail-closed behaviour --------------------------------------------------------------------------------------------------


def test_without_an_intake_the_triage_fails_closed_with_hold_f1_gate():
    result = completeness_triage(CaseSpec.model_validate(BASE_CASE))
    assert result.verdict == "HOLD" and result.intake_supplied is False
    assert result.abstention.code == "HOLD_F1_GATE" and result.abstention.message == MESSAGES["HOLD_F1_GATE"]
    assert ("R01", None) in flagged(result)


def test_a_case_with_a_reference_but_nothing_to_analyse_holds_with_the_second_code():
    case, intake = make(lambda c, i: c.update(phenotype_terms=terms([]), variants=[]))
    result = completeness_triage(CaseSpec.model_validate(case), CaseIntake.model_validate(intake))
    assert result.abstention.code == "HOLD_NOTHING_TO_ANALYSE"


def test_gate_failure_takes_precedence_over_nothing_to_analyse():
    case, intake = make(lambda c, i: (c.update(phenotype_terms=terms([]), variants=[]), i.update(f1_gate="CLOSED")))
    result = completeness_triage(CaseSpec.model_validate(case), CaseIntake.model_validate(intake))
    assert result.abstention.code == "HOLD_F1_GATE"
    assert {"R01", "R02"} <= {rule for rule, _ in flagged(result)}


def test_a_prior_variant_that_names_an_unlisted_test_holds_as_schema_with_its_path():
    def mutation(case, intake):
        intake["prior_variants_status"] = "LISTED"
        intake["prior_variants"] = [dict(V01, test_id="T09")]

    case, intake = make(mutation)
    result = completeness_triage(CaseSpec.model_validate(case), CaseIntake.model_validate(intake))
    assert result.verdict == "HOLD" and result.abstention.code == "HOLD_SCHEMA"
    assert result.abstention.fields == ["prior_variants.0.test_id"]
    assert result.spec_hash.startswith("sha256:")


def test_triage_raw_returns_the_same_result_as_the_typed_call_when_inputs_are_valid():
    case, intake = make(CASES["R05_no_onset"][0])
    typed = completeness_triage(CaseSpec.model_validate(case), CaseIntake.model_validate(intake))
    assert triage_raw(case, intake) == typed
    assert triage_raw(case) == completeness_triage(CaseSpec.model_validate(case))


def test_triage_raw_collects_paths_from_both_inputs():
    case, intake = make(lambda c, i: (c.update(f1_case_ref="has spaces"), i.update(f1_gate="MAYBE")))
    result = triage_raw(case, intake)
    assert result.abstention.fields == ["case_spec.f1_case_ref", "intake.f1_gate"]


# ---- ledger, flags, priorities ----------------------------------------------------------------------------------------------


def ledger_rows(mutation):
    return {row.test_id: row for row in run(mutation).ledger}


def test_elapsed_years_classify_as_same_year_possibly_over_one_year_and_over_one_year():
    rows = ledger_rows(lambda c, i: (row_of(c).update(report_year=2026), row_of(c, "T02").update(report_year=2025)))
    assert (rows["T01"].elapsed_class, rows["T01"].years_elapsed) == ("SAME_YEAR", 0)
    assert (rows["T02"].elapsed_class, rows["T02"].years_elapsed) == ("POSSIBLY_GT_1Y", 1)
    assert [r.reason for r in rows["T02"].rerun] == ["ELAPSED_POSSIBLY_OVER_1Y", "PHENOTYPE_UPDATED_SINCE_TEST"]
    rows = ledger_rows(lambda c, i: row_of(c).update(report_year=2024))
    assert rows["T01"].elapsed_class == "GT_1Y" and rows["T01"].rerun[0].restart_stage == "S03"


def test_a_report_year_after_the_intake_year_counts_as_the_same_year():
    rows = ledger_rows(lambda c, i: row_of(c).update(report_year=2027))
    assert (rows["T01"].elapsed_class, rows["T01"].years_elapsed) == ("SAME_YEAR", -1)


def test_an_unknown_report_year_gives_unknown_elapsed_class():
    assert ledger_rows(lambda c, i: row_of(c).update(report_year=None))["T01"].elapsed_class == "UNKNOWN"


def test_only_an_exome_or_genome_read_genome_wide_with_a_negative_result_is_a_strong_negative():
    rows = ledger_rows(lambda c, i: None)
    assert rows["T01"].strong_negative and not rows["T02"].strong_negative
    panel = ledger_rows(lambda c, i: row_of(c).update(method="TARGETED_PANEL", analysis_scope="GENE_PANEL"))
    assert not panel["T01"].strong_negative
    virtual_panel = ledger_rows(lambda c, i: row_of(c).update(analysis_scope="GENE_PANEL"))
    assert not virtual_panel["T01"].strong_negative
    vus = ledger_rows(lambda c, i: row_of(c).update(result="VUS_ONLY"))
    assert not vus["T01"].strong_negative


def test_basis_is_self_reported_when_neither_a_report_nor_raw_data_is_held():
    assert ledger_rows(lambda c, i: row_of(c).update(data_available=[]))["T01"].basis == "SELF_REPORTED"
    assert ledger_rows(lambda c, i: row_of(c).update(data_available=["TARGET_BED"]))["T01"].basis == "SELF_REPORTED"
    assert ledger_rows(lambda c, i: None)["T01"].basis == "REPORT_OR_RAW_DATA_HELD"


def test_rerun_lists_updated_phenotype_and_reported_variants():
    def mutation(case, intake):
        with_vus(case, intake)
        intake["phenotyping"]["last_review_year"] = 2026
        row_of(case).update(report_year=2025)

    reasons = {r.reason for r in run(mutation).ledger[0].rerun}
    assert {"PHENOTYPE_UPDATED_SINCE_TEST", "VARIANTS_REPORTED", "ELAPSED_POSSIBLY_OVER_1Y"} == reasons


def first_prior_variant(mutation):
    return run(mutation).prior_variants[0]


def test_prior_variant_flags_are_raised_and_priority_is_high():
    def mutation(case, intake):
        with_vus(case, intake, reported_gene_moi="AR", zygosity="HET", lab_phenotype_fit="MISFIT")
        row_of(case).update(report_year=2014)

    row = first_prior_variant(mutation)
    assert set(row.flags) == {"REPORTED_AT_OR_BEFORE_ACMG_2015", "SINGLE_HET_IN_RECESSIVE_GENE", "LAB_PHENOTYPE_MISFIT"}
    assert row.priority == "HIGH"


def test_two_variants_in_one_recessive_gene_do_not_get_the_single_het_flag():
    def mutation(case, intake):
        with_vus(case, intake, reported_gene_moi="AR", zygosity="HET")
        intake["prior_variants"].append(dict(V01, variant_id="V02", reported_gene_moi="AR", zygosity="HET"))

    assert all("SINGLE_HET_IN_RECESSIVE_GENE" not in row.flags for row in run(mutation).prior_variants)


def test_reported_benign_is_low_and_unflagged_uncertain_is_medium():
    low = first_prior_variant(lambda c, i: with_vus(c, i, reported_class="BENIGN"))
    assert (low.priority, low.flags) == ("LOW", [])
    medium = first_prior_variant(lambda c, i: with_vus(c, i))
    assert (medium.priority, medium.flags) == ("MEDIUM", [])
    assert first_prior_variant(lambda c, i: with_vus(c, i, reported_class="LIKELY_BENIGN", lab_phenotype_fit="MISFIT")).priority == "LOW"


# ---- configuration ----------------------------------------------------------------------------------------------------------


def test_defaults_are_the_s19_picks_and_are_marked_unverified_in_the_source():
    assert (DEFAULT_CONFIG.min_present_terms, DEFAULT_CONFIG.pre_acmg_year, DEFAULT_CONFIG.review_stale_after_years) == (3, 2015, 1)
    source = Path(intake_module.__file__).read_text(encoding="utf-8")
    assert source.count("UNVERIFIED default") == 3


def test_min_present_terms_is_a_parameter():
    two_terms = CASES["R04_two_terms"][0]
    assert ("R04", None) in flagged(run(two_terms))
    assert ("R04", None) not in flagged(run(two_terms, config=TriageConfig(min_present_terms=2)))
    assert ("R04", None) in flagged(run(lambda c, i: None, config=TriageConfig(min_present_terms=6)))


def test_review_stale_after_years_is_a_parameter():
    stale = CASES["R06_review_old"][0]
    assert ("R06", None) in flagged(run(stale))
    assert ("R06", None) not in flagged(run(stale, config=TriageConfig(review_stale_after_years=3)))


def test_pre_acmg_year_is_a_parameter():
    def mutation(case, intake):
        with_vus(case, intake)
        row_of(case).update(report_year=2018)

    assert first_prior_variant(mutation).flags == []
    assert run(mutation, config=TriageConfig(pre_acmg_year=2018)).prior_variants[0].flags == ["REPORTED_AT_OR_BEFORE_ACMG_2015"]


@pytest.mark.parametrize("bad", [{"min_present_terms": 0}, {"min_present_terms": 61}, {"pre_acmg_year": 1800}, {"review_stale_after_years": 0}, {"unknown": 1}])
def test_config_values_are_bounded(bad):
    with pytest.raises(ValidationError):
        TriageConfig(**bad)


# ---- requests ---------------------------------------------------------------------------------------------------------------


def test_requests_are_coded_deduplicated_and_ordered_by_priority_then_code():
    def mutation(case, intake):
        intake["f1_gate"] = "UNKNOWN"
        intake["family"]["parents_available"] = "UNKNOWN"
        intake["ancestry_status"] = "NOT_DECLARED"
        row_of(case).update(report_year=None, data_available=[])

    result = run(mutation)
    assert [(r.priority, r.item_code) for r in result.requests] == [
        ("HIGH", "ASK_F1_GATE"), ("MEDIUM", "ASK_PARENTS"), ("MEDIUM", "ASK_TEST_YEAR:T01"), ("LOW", "ASK_ANCESTRY_STATUS"), ("LOW", "ASK_RAW_DATA:T01"),
        ("LOW", "ASK_REPORT_COPY:T01"),
    ]
    assert result.feeds.s05["open_request_codes"] == [r.item_code for r in result.requests]
    assert all(r.kind == "intake_item" and r.source == "S19" and r.gain is None for r in result.requests)


def test_each_checklist_item_carries_the_consumers_of_its_rule():
    for item in run(CASES["R07_tests_unknown"][0]).checklist:
        assert item.consumers == RULES[item.rule][2]


# ---- feeds, determinism, hashes ---------------------------------------------------------------------------------------------


def test_feeds_summarise_the_inputs_for_the_downstream_stages():
    feeds = run().feeds
    assert feeds.s01 == {"may_run": True, "n_present": 5, "n_absent": 2, "onset_known": True, "phenotype_source": "CLINICIAN_CODED", "review_age_years": 0}
    assert feeds.s02["coverage_ingest_test_ids"] == ["T01"] and feeds.s02["coverage_unknown_test_ids"] == []
    assert feeds.s03["prior_negative_test_ids"] == ["T01"] and feeds.s03["ancestry_status"] == "DECLARED_SELF"
    assert [t["test_id"] for t in feeds.s05["tests_done"]] == ["T01", "T02"]
    assert feeds.s08["phenotype_review_year"] == 2026 and feeds.s04["prior_reports"] == []


def test_two_runs_give_identical_canonical_json():
    assert canonical_json(run()) == canonical_json(run())


def test_a_changed_intake_changes_intake_hash_but_not_spec_hash():
    base = run()
    changed = run(lambda c, i: i["phenotyping"].update(source="PATIENT_REPORTED"))
    assert changed.intake_hash != base.intake_hash and changed.spec_hash == base.spec_hash


def test_a_changed_ledger_row_changes_spec_hash_but_not_intake_hash():
    base = run()
    changed = run(lambda c, i: row_of(c).update(report_year=2023))
    assert changed.spec_hash != base.spec_hash and changed.intake_hash == base.intake_hash


def test_triage_does_not_depend_on_the_order_of_case_lists():
    case, intake = make(lambda c, i: None)
    shuffled = copy.deepcopy(case)
    shuffled["phenotype_terms"].reverse()
    shuffled["prior_tests"].reverse()
    assert run() == completeness_triage(CaseSpec.model_validate(shuffled), CaseIntake.model_validate(intake))


def test_triage_result_is_frozen_and_json_serialisable_with_the_canonical_helper():
    result = run()
    with pytest.raises(ValidationError):
        result.verdict = "HOLD"
    assert canonical_json(result).startswith('{"abstention":null,"calibration":"NOT_CALIBRATED_V0"')


# ---- CaseIntake validation --------------------------------------------------------------------------------------------------


def intake_with(**overrides):
    return CaseIntake.model_validate({**copy.deepcopy(BASE_INTAKE), **overrides})


@pytest.mark.parametrize(
    "overrides",
    [
        {"prior_variants_status": "LISTED"},
        {"prior_variants_status": "NONE_REPORTED", "prior_variants": [V01]},
        {"prior_variants_status": "LISTED", "prior_variants": [V01, dict(V01)]},
        {"f1_gate": "MAYBE"},
        {"intake_year": 1999},
        {"ancestry_status": "UNKNOWN"},
        {"family": {**BASE_INTAKE["family"], "parental_consanguinity": "NO_IDEA"}},
        {"samples": {**BASE_INTAKE["samples"], "extra": "YES"}},
        {"patient_name": "x"},
    ],
)
def test_case_intake_rejects_inconsistent_or_uncoded_values(overrides):
    with pytest.raises(ValidationError):
        intake_with(**overrides)


def test_a_prior_variant_needs_a_gene_or_a_coordinate():
    with pytest.raises(ValidationError):
        PriorVariant.model_validate(dict(V01, gene=None, hgvs_g=None, hgvs_c=None))
    assert PriorVariant.model_validate(dict(V01, gene=None, hgvs_g=None, hgvs_c="NM_000481.4:c.100A>G")).gene is None


@pytest.mark.parametrize("hgvs_g", ["chr2:g.200000001C>T synthetic note", "2:g.5AC", "NC_000002.12:g.5C>T", "chr2:200000001C>T"])
def test_prior_variant_hgvs_g_is_a_format_filter(hgvs_g):
    with pytest.raises(ValidationError):
        PriorVariant.model_validate(dict(V01, hgvs_g=hgvs_g))


def test_the_unknown_intake_is_fail_closed_in_every_field():
    unknown = CaseIntake.unknown(2026)
    assert unknown.f1_gate == "UNKNOWN" and unknown.prior_variants_status == "UNKNOWN" and unknown.family.parents_available == "UNKNOWN"
    assert set(unknown.samples.model_dump().values()) == {"UNKNOWN"} and unknown.ancestry_status == "NOT_DECLARED"


def test_present_and_absent_term_constants_used_by_the_fixtures_are_what_the_tests_assume():
    assert len(PRESENT) == 5 and len(ABSENT) == 2
