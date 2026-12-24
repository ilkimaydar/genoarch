"""Tests for the IMP06 reference corpus run: all 177 SYNTHETIC cases through the bridge and the rule-table engine.

The counts below are the ones the run prints (`python -m genoarch_intake.corpus ...`); a change in either the bridge, the engine or the corpus shows here.
"""
import copy

import pytest
from genoarch_intake.bridge import convert
from genoarch_intake.corpus import (
    COMPARED,
    DELETE,
    EXAMPLE_NAMES,
    apply_sets,
    case_file,
    compact,
    format_report,
    load_corpus,
    load_examples,
    main,
    run_corpus,
)
from genoarch_intake.engine import RuleEngine
from genoarch_schema import triage_raw as schema_triage_raw

from ._fixtures import CORPUS_PATH, FIXTURE_DIR, corpus, example

CASES = corpus()["cases"]
EXAMPLES = load_examples(FIXTURE_DIR)
REPORT = run_corpus(corpus(), EXAMPLES)
BY_NAME = {o.name: o for o in REPORT.outcomes}


def test_corpus_has_177_cases_with_unique_names():
    assert len(CASES) == 177
    assert len({c["name"] for c in CASES}) == 177
    assert corpus()["_label"].startswith("SYNTHETIC - ")


def test_corpus_expected_verdict_counts():
    assert REPORT.s19_verdicts == {"HOLD": 65, "READY": 62, "READY_WITH_LIMITS": 50}


def test_counts_as_printed():
    assert REPORT.counts == {
        "cases": 177,
        "s19_hold_schema": 60,
        "s19_accepted": 117,
        "shipped_triage_raw_hold_schema": 177,
        "converted": 117,
        "refused": 60,
        "s19_accepted_and_converted": 116,
        "s19_accepted_and_refused": 1,
        "s19_hold_schema_and_refused": 59,
        "s19_hold_schema_but_converted": 1,
        "s19_hold_schema_converted_and_hold_schema_by_engine": 1,
        "converted_all_compared_parts_equal": 117,
        "converted_with_a_difference": 0,
        "converted_with_refusal_field_paths_different": 1,
        "refused_with_same_field_paths_as_s19": 49,
        "refused_with_other_field_paths_than_s19": 10,
    }


def test_refusal_codes_as_printed():
    assert REPORT.refusal_codes == {"BOTH_SHAPES_INVALID": 1, "CASE_SPEC_RULE_VIOLATION": 3, "INTAKE_SHAPE_INVALID": 44, "SPEC_SHAPE_INVALID": 12}
    assert REPORT.s19_accepted_refused_codes == {"INTAKE_SHAPE_INVALID": 1}


def test_the_shipped_triage_raw_rejects_every_case():
    """The gap the bridge closes: IMP01's triage_raw gives HOLD_SCHEMA for all 177."""
    for case in CASES:
        raw = case_file(case, EXAMPLES)
        out = schema_triage_raw(raw["case_spec"], raw["case_intake"])
        assert out.abstention is not None and out.abstention.code == "HOLD_SCHEMA", case["name"]


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["name"])
def test_each_case(case):
    """A converted case gives the S19 reference result on every compared part; a refused one is a case S19 rejects, except the one named below."""
    outcome = BY_NAME[case["name"]]
    if outcome.converted:
        assert outcome.differs == []
    elif case["name"] == "intake_year_float_integral":
        assert outcome.refusal_code == "INTAKE_SHAPE_INVALID" and outcome.refusal_paths == ["case_intake.intake_year"]
    else:
        assert outcome.s19_hold_schema, f"{case['name']} is refused although S19 accepts it"
        assert outcome.refusal_code is not None and outcome.refusal_paths


def test_the_only_case_s19_accepts_and_the_bridge_refuses():
    refused = [o.name for o in REPORT.outcomes if (not o.converted) and not o.s19_hold_schema]
    assert refused == ["intake_year_float_integral"]


def test_the_only_case_s19_rejects_and_the_bridge_converts():
    converted = [o.name for o in REPORT.outcomes if o.converted and o.s19_hold_schema]
    assert converted == ["bad_variant_test_not_listed"]
    out = BY_NAME["bad_variant_test_not_listed"]
    assert out.verdict == "HOLD"


S19_REJECTED = [c for c in CASES if c["expected"]["abstention"] and c["expected"]["abstention"]["code"] == "HOLD_SCHEMA"]


@pytest.mark.parametrize("case", S19_REJECTED, ids=lambda c: c["name"])
def test_refusal_paths_name_the_same_fields_or_a_documented_difference(case):
    outcome = BY_NAME[case["name"]]
    documented = {
        "bad_status_without_list", "bad_list_without_status", "bad_variants_status_listed_empty", "bad_variants_listed_status_none", "bad_duplicate_test_id",
        "bad_duplicate_variant_id", "bad_duplicate_data_kind", "bad_spec_is_list", "bad_intake_is_string", "bad_both_invalid", "bad_variant_test_not_listed",
    }
    if case["name"] in documented:
        assert outcome.paths_equal is not True
    else:
        assert outcome.paths_equal is True, (case["name"], outcome.refusal_paths, case["expected"]["abstention"]["fields"])


def test_compact_form_reproduces_the_s19_expected_block_for_every_converted_case():
    engine = RuleEngine()
    for case in CASES:
        converted = convert(case_file(case, EXAMPLES))
        if not converted.ok:
            continue
        mine = compact(engine.triage(converted.case, converted.intake))
        expected = case["expected"]
        for key in COMPARED:
            if key == "case_ref" and case["expected"]["abstention"] and case["expected"]["abstention"]["code"] == "HOLD_SCHEMA":
                continue
            if key == "abstention":
                assert (mine[key] or {}).get("code") == (expected[key] or {}).get("code"), case["name"]
            else:
                assert mine[key] == expected[key], (case["name"], key)


def test_report_text_is_stable_and_complete():
    text = format_report(REPORT)
    assert text == format_report(run_corpus(corpus(), EXAMPLES))
    assert text.startswith("corpus cases: 177\n")
    assert "converted: 117" in text and "refused: 60" in text
    assert "refused although S19 accepts: intake_year_float_integral" in text
    assert "compared parts that differ: none" in text


def test_main_prints_the_report_and_returns_zero(capsys):
    assert main([str(CORPUS_PATH), str(FIXTURE_DIR)]) == 0
    assert capsys.readouterr().out == format_report(REPORT)


def test_main_usage(capsys):
    assert main([]) == 2
    assert "usage" in capsys.readouterr().err


def test_load_helpers():
    assert load_corpus(CORPUS_PATH)["ruleset_version"] == "S19-rules-0.1"
    assert set(load_examples(FIXTURE_DIR)) == set(EXAMPLE_NAMES)


# ---- apply_sets: the same semantics as the corpus builder --------------------------------------------------------------------------
def test_apply_sets_dotted_paths():
    base = example("complete")
    spec, intake = apply_sets(base["case_spec"], base["case_intake"], {"spec.sex": "M", "intake.prior_tests.0.method": "CMA", "intake.family.pedigree": "NONE"})
    assert spec["sex"] == "M" and intake["prior_tests"][0]["method"] == "CMA" and intake["family"]["pedigree"] == "NONE"
    assert base["case_spec"]["sex"] == "F"


def test_apply_sets_delete_and_whole_half():
    base = example("complete")
    spec, intake = apply_sets(base["case_spec"], base["case_intake"], {"intake.family": DELETE, "spec": []})
    assert "family" not in intake and spec == []


def test_apply_sets_does_not_touch_the_base():
    base = example("complete")
    before = copy.deepcopy(base)
    apply_sets(base["case_spec"], base["case_intake"], {"spec.variants": [], "intake.samples.proband_dna": "NO"})
    assert base == before


def test_case_file_reconstructs_the_example_cases():
    for name in ("complete", "incomplete", "hold"):
        case = next(c for c in CASES if c["name"] == "example_" + name)
        built = case_file(case, EXAMPLES)
        assert built == {"case_spec": example(name)["case_spec"], "case_intake": example(name)["case_intake"]}
