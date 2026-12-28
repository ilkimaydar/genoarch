"""Equivalence of the table-driven engine and `genoarch_schema.completeness_triage`: identical canonical JSON on every example and generated case."""
import copy
import json
from pathlib import Path

import genoarch_schema
import pytest
from genoarch_intake import equivalence, synth
from genoarch_intake.engine import RuleEngine
from genoarch_intake.table import compile_table, default_table
from genoarch_schema import CaseIntake, CaseSpec, canonical_json, completeness_triage
from genoarch_schema import triage_raw as schema_triage_raw

EXAMPLES = Path(genoarch_schema.__file__).resolve().parent.parent / "examples"
CASE_FILES = sorted(EXAMPLES.glob("*.synthetic.json"))
INVALID_FILES = sorted((EXAMPLES / "invalid").glob("*.synthetic.json"))
ENGINE = RuleEngine()
SEED = 20261223


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def assert_same(reference, ours):
    assert canonical_json(reference).encode("utf-8") == canonical_json(ours).encode("utf-8")


def test_the_example_files_are_found():
    assert len(CASE_FILES) == 5 and len(INVALID_FILES) >= 15


@pytest.mark.parametrize("path", CASE_FILES, ids=[p.name.split(".")[0] for p in CASE_FILES])
def test_shipped_case_examples_give_identical_bytes_with_and_without_an_intake(path):
    document = load(path)
    for raw_intake in (document["intake"], None):
        assert_same(schema_triage_raw(document["case_spec"], raw_intake), ENGINE.triage_raw(document["case_spec"], raw_intake))
        try:
            case = CaseSpec.model_validate(document["case_spec"])
            intake = CaseIntake.model_validate(raw_intake) if raw_intake is not None else None
        except ValueError:
            continue
        assert_same(completeness_triage(case, intake), ENGINE.triage(case, intake))


@pytest.mark.parametrize("path", INVALID_FILES, ids=[p.name.split(".")[0] for p in INVALID_FILES])
def test_shipped_invalid_examples_give_identical_bytes(path):
    document = load(path)
    good = load(CASE_FILES[0])
    breaks, body = document["breaks"], document["document"]
    if breaks.startswith("CS"):
        pairs = [(body, None), (body, good["intake"])]
    elif breaks.startswith("IN"):
        pairs = [(good["case_spec"], body)]
    else:
        pairs = []  # the PH and RN examples are not triage inputs
    for raw_case, raw_intake in pairs:
        assert_same(schema_triage_raw(raw_case, raw_intake), ENGINE.triage_raw(raw_case, raw_intake))


def test_the_ported_checks_and_the_pairwise_cases_give_identical_bytes():
    checks = equivalence.compare_cases((built for _, built in synth.check_cases()), source="checks")
    pairs = equivalence.compare_cases((p.case for p in synth.pairwise_cases() if p.case is not None), source="pairwise")
    assert checks.differences == [] and pairs.differences == []
    assert checks.compared >= 42 and pairs.compared >= 2 * 178


def test_at_least_500_seeded_generated_cases_give_identical_bytes():
    report = equivalence.compare_cases(synth.random_cases(SEED, 600), source="random")
    assert report.differences == []
    assert report.compared >= 1000 and report.identical == report.compared  # 600 cases through triage_raw, and the valid ones also through triage
    assert set(report.by_verdict) == {"READY", "READY_WITH_LIMITS", "HOLD"}
    assert set(report.by_abstention) == {"NONE", "HOLD_F1_GATE", "HOLD_NOTHING_TO_ANALYSE", "HOLD_SCHEMA"}


def test_generated_cases_that_fail_validation_give_identical_bytes():
    report = equivalence.compare_cases((synth.random_raw_case(SEED + n) for n in range(300)), source="random_raw")
    assert report.differences == []
    assert report.by_abstention["HOLD_SCHEMA"] >= 30


def test_the_full_run_reports_no_difference_and_counts_every_source():
    report = equivalence.run_equivalence(SEED, 120)
    assert report.differences == [] and report.identical == report.compared
    assert set(report.by_source) == {"checks", "pairwise", "random", "random_raw"}
    assert report.lines()[1] == f"identical bytes: {report.compared}" and report.lines()[2] == "differences: 0"


def test_a_difference_is_reported_not_hidden():
    raw = copy.deepcopy(dict(default_table().raw))
    next(r for r in raw["rules"] if r["id"] == "R05")["outcomes"][0]["when"] = "case.onset_hpo != null"  # an engine that disagrees on purpose
    report = equivalence.compare_cases(synth.random_cases(SEED, 40), source="random", engine=RuleEngine(compile_table(raw)))
    assert report.differences and report.identical < report.compared
    first = report.differences[0]
    assert first.name.startswith("RANDOM_") and first.entry_point in ("triage", "triage_raw") and first.position > 0
    assert first.reference != first.engine
    text = "\n".join(report.lines())
    assert "DIFFERENCE RANDOM_" in text and f"differences: {len(report.differences)}" in text


def test_the_first_difference_helper():
    assert equivalence._first_difference("abcd", "abXd") == 2
    assert equivalence._first_difference("abc", "abcd") == 3
    assert equivalence._first_difference("same", "same") == 4


def test_report_merge_adds_counts():
    one = equivalence.compare_cases(synth.random_cases(1, 5), source="a")
    two = equivalence.compare_cases(synth.random_cases(10, 5), source="b")
    total = equivalence.EquivalenceReport()
    total.merge(one)
    total.merge(two)
    assert total.compared == one.compared + two.compared and total.by_source == {"a": one.compared, "b": two.compared}


def test_main_prints_counts_and_exits_zero_when_identical(capsys):
    assert equivalence.main(["5", "30"]) == 0
    out = capsys.readouterr().out
    assert "differences: 0" in out and "compared: " in out


def test_main_rejects_bad_arguments(capsys):
    assert equivalence.main(["x"]) == 2
    assert equivalence.main(["1", "2", "3"]) == 2
    assert "usage" in capsys.readouterr().err
