"""T3 replay wiring and the R0 integrity check (task 5)."""

from __future__ import annotations

import pytest
from genoarch_qa import GoldenManifest, attribute_change, golden_diff
from genoarch_release_gate import (
    ReplayUnavailable,
    attribute_cases,
    delta_with_integrity,
    manifest_digest,
    r0_integrity,
    refusing_replay,
    replay_case,
    run_t3,
    synthetic_t3_case,
    t3_measurement,
)
from genoarch_release_gate.worked_example import r0_manifest_from

from ._helpers import load_example, t1_case

ROWS = load_example()["t3"]["cases"]
STORED = {r["case_id"]: r["stored_output"] for r in ROWS}
CASES = [synthetic_t3_case(r["case_id"], r["asof"], r["stored_output"]) for r in ROWS]


def same(case):
    return STORED[case.case_id]


def test_twenty_identical_replays_pass():
    report = run_t3(CASES, same)
    m = t3_measurement(report, {"hpo": "x"})
    assert report.identical_count == 20 and not report.mismatched and m.criterion_id == "S08-a"
    assert m.status == "PASS" and m.measured == "20 of 20 replays identical" and m.pins == {"hpo": "x"}


def test_one_changed_output_fails_and_names_the_case():
    def drifted(case):
        out = dict(STORED[case.case_id])
        if case.case_id == "T3-SYN-007":
            out["score"] = 9.99
        return out

    report = run_t3(CASES, drifted)
    m = t3_measurement(report)
    assert report.mismatched == ("T3-SYN-007",) and m.status == "FAIL" and m.measured == "19 of 20 replays identical" and "T3-SYN-007" in m.note


def test_a_replay_that_disagrees_with_itself_is_not_identical():
    counter = {"n": 0}

    def flaky(case):
        counter["n"] += 1
        return {"score": counter["n"]}

    outcome = replay_case(CASES[0], flaky)
    assert not outcome.deterministic and not outcome.identical and "different hashes" in outcome.note and len(set(outcome.run_hashes)) == 2


def test_replays_run_as_often_as_the_case_says():
    calls = []
    replay_case(synthetic_t3_case("T3-SYN-900", "2023-01-01", {"a": 1}, runs=5), lambda c: calls.append(1) or {"a": 1})
    assert len(calls) == 5


def test_no_replay_function_is_not_run_never_pass():
    report = run_t3(CASES)
    m = t3_measurement(report)
    assert len(report.unreplayed) == 20 and m.status == "NOT_RUN" and m.reason_code == "NOT_RUN" and "could not be replayed" in m.note
    with pytest.raises(ReplayUnavailable):
        refusing_replay(CASES[0])


def test_fewer_than_the_cohort_is_not_run_and_a_mismatch_still_fails():
    small = run_t3(CASES[:19], same)
    m = t3_measurement(small)
    assert m.status == "NOT_RUN" and "19 T3 cases supplied; the criterion needs 20" in m.note
    assert t3_measurement(run_t3(CASES[:3], lambda c: {"x": 1})).status == "FAIL"
    assert t3_measurement(run_t3([], same)).status == "NOT_RUN"


def test_a_case_without_a_stored_hash_cannot_reproduce_one():
    case = synthetic_t3_case("T3-SYN-901", "2023-01-01", {"a": 1})
    no_hash = case.model_copy(update={"expected": case.expected.model_copy(update={"output_hash": None, "fields": case.expected.fields})})
    outcome = replay_case(no_hash, lambda c: {"a": 1})
    assert not outcome.identical and "no output hash" in outcome.note


def test_other_tiers_are_ignored_and_a_non_t3_case_is_refused_by_replay_case():
    report = run_t3([t1_case()] + CASES, same)
    assert len(report.outcomes) == 20
    with pytest.raises(ValueError):
        replay_case(t1_case(), same)


# ---------------------------------------------------------------------------------------------------------------------- R0 integrity
R0 = r0_manifest_from(ROWS)
FROZEN = load_example()["t3"]["r0_frozen_digest"]


def test_the_example_digest_is_the_manifest_digest_and_r0_is_reproduced():
    assert manifest_digest(R0) == FROZEN and isinstance(R0, GoldenManifest)
    assert r0_integrity(R0, FROZEN, same) == "reproduced"


def test_an_edited_manifest_is_a_mismatch_before_any_replay():
    edited = R0.model_copy(update={"manifest_version": "edited"})
    called = []
    assert r0_integrity(edited, FROZEN, lambda c: called.append(1) or STORED[c.case_id]) == "mismatch" and not called


def test_a_replay_that_differs_is_a_mismatch_and_missing_inputs_are_not_run():
    assert r0_integrity(R0, FROZEN, lambda c: {"other": 1}) == "mismatch"
    assert r0_integrity(R0, None, same) == "not_run"
    assert r0_integrity(R0, FROZEN) == "not_run"  # the default replay refuses
    no_t3 = GoldenManifest.model_validate({"_label": "SYNTHETIC", "manifest_version": "s", "pins": {}, "tiers": {"T1": "x"}, "cases": [t1_case()]})
    assert r0_integrity(no_t3, manifest_digest(no_t3), same) == "not_run"


# -------------------------------------------------------------------------------------------------------------------------- attribution
DELTA = {"minimal_sets": [["hpo"]], "code_only_replay": "same", "unattributable": []}


def test_the_measured_integrity_replaces_the_one_in_the_delta():
    assert delta_with_integrity({**DELTA, "integrity": "reproduced"}, "mismatch")["integrity"] == "mismatch"
    assert delta_with_integrity(None, "not_run") == {"integrity": "not_run"}
    with pytest.raises(ValueError):
        delta_with_integrity(DELTA, "yes")


def test_causes_follow_the_integrity_and_a_mismatch_means_hold():
    assert attribute_cases(["SYN-2", "SYN-1"], DELTA, "reproduced", {"hpo": "data pin"}) == {"SYN-1": "data pin", "SYN-2": "data pin"}
    assert attribute_cases(["SYN-1"], DELTA, "reproduced", {"hpo": "model"}) == {"SYN-1": "model"}
    unattributed = attribute_cases(["SYN-1"], DELTA, "mismatch")
    assert unattributed == {"SYN-1": "unattributable"} and attribute_change(delta_with_integrity(DELTA, "mismatch")).cause == "unattributable"
    from genoarch_qa import compare_case

    result = compare_case(t1_case(value="D1"), {"disease": "D9"})
    assert golden_diff([result], unattributed).changed_unattributed == 1
    assert golden_diff([result], attribute_cases(["SYN-A"], DELTA, "reproduced")).changed_attributed == 1
    assert attribute_cases(["SYN-A"], None, "reproduced") == {"SYN-A": "unattributable"}


@pytest.mark.parametrize("cohort_size", [0, -5])
def test_a_cohort_of_zero_or_less_with_no_replay_is_not_a_pass(cohort_size):
    # VER20-59-1: before the fix this gave PASS "0 of 0 replays identical".
    m = t3_measurement(run_t3([], same, cohort_size=cohort_size))
    assert m.status == "NOT_RUN" and m.measured is None
    m = t3_measurement(run_t3(CASES, same, cohort_size=cohort_size))
    assert m.status == "PASS" and m.measured == f"{len(CASES)} of {len(CASES)} replays identical"
