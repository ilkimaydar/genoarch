"""Golden comparison: canonical hash first, then per-field rules; tolerance edge cases; the diff counts; the explicit update record; attribution."""
from __future__ import annotations

import math

import pytest
from genoarch_qa import golden
from genoarch_qa.attribution import attribute_change
from genoarch_qa.models import FieldRule, GoldenCase, GoldenDiff, GoldenManifest
from genoarch_schema.canonical import sha256_hex

from . import _helpers as h


def rule(kind, value, path="x", tol=None) -> FieldRule:
    return FieldRule(path=path, rule=kind, value=value, abs_tol=tol)


def ok(kind, expected, actual, tol=None) -> bool:
    return golden.check_field(rule(kind, expected, tol=tol), {"x": actual}).ok


# ---- exact ------------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize(("expected", "actual", "same"), [
    ("D4", "D4", True), ("D4", "D7", False), (1, 1.0, True), (1, True, False), (0, False, False), (None, None, True), (None, 0, False),
    ([], [], True), ([1, 2], [2, 1], False), ({"a": 1, "b": 2}, {"b": 2, "a": 1}, True), ({"a": 1}, {"a": 1, "b": 2}, False), ("1", 1, False),
    (0.1, 0.1, True), (0.1, 0.1 + 1e-16, False), (0.1, 0.1000001, False), ("é", "é", True)])
def test_exact(expected, actual, same):
    assert ok("exact", expected, actual) is same


def test_exact_missing_path_fails():
    result = golden.check_field(rule("exact", 1, path="a.b"), {"a": {}})
    assert not result.ok and "absent" in result.reason


def test_exact_on_a_value_that_cannot_be_hashed_fails():
    assert not golden.check_field(rule("exact", 1), {"x": {1, 2}}).ok
    assert not golden.check_field(rule("exact", 1), {"x": float("nan")}).ok


# ---- abs_tol ------------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize(("expected", "actual", "tol", "same"), [
    (0.5, 0.5, 0.0, True), (0.5, 0.5000001, 0.0, False), (1.0, 1.5, 0.5, True), (1.0, 1.5000000000000002, 0.5, False), (1.0, 0.5, 0.5, True),
    (1, 1.4, 0.5, True), (0.5, 0.5 + 1e-9, 1e-9 * 2, True), (0.0, -0.0, 0.0, True), (-1.0, -1.2, 0.2, True), (-1.0, -1.2, 0.19999999999999, False),
    (5, 5, 0, True),
    (1e300, 1e300, 0.0, True), (0.3, 0.1 + 0.2, 1e-15, True), (0.3, 0.1 + 0.2, 0.0, False)])
def test_abs_tol(expected, actual, tol, same):
    assert ok("abs_tol", expected, actual, tol) is same


@pytest.mark.parametrize("actual", [float("nan"), float("inf"), float("-inf"), True, False, "0.5", None, [0.5]])
def test_abs_tol_refuses_non_numbers(actual):
    assert not ok("abs_tol", 0.5, actual, 1.0)


def test_abs_tol_huge_integers_do_not_raise():
    assert not golden.check_field(rule("abs_tol", 1.0, tol=1.0), {"x": 10**400}).ok  # a huge int against a float cannot be compared: a failure, not an error
    assert golden.check_field(rule("abs_tol", 10**400, tol=1.0), {"x": 10**400}).ok  # two huge ints are compared exactly


def test_abs_tol_is_symmetric():
    assert ok("abs_tol", 1.0, 1.25, 0.25) == ok("abs_tol", 1.25, 1.0, 0.25)


def test_js_python_gap_is_inside_the_example_tolerance():
    """SL10 4.1: JavaScript and Python floats differ by at most 8.9e-16 where they differ; the example abs_tol is 1e-9."""
    assert ok("abs_tol", 0.5, 0.5 + 8.9e-16, 1e-9)


# ---- rank_set -----------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize(("expected", "actual", "same"), [
    (["G1", "G2", "G3"], ["G3", "G1", "G2"], True), (["G1", "G2", "G3"], ["G1", "G2", "G4"], False), (["G1", "G2"], ["G1", "G2", "G3"], False),
    (["G1", "G2"], ["G1"], False), (["G1", "G2"], ["G1", "G1"], False), (["G1", "G2"], ["G1", "G2", "G2"], False), ([], [], True), ([1, 2], [2, 1], True),
    ([1, 2], [2.0, 1.0], True), ([["a"], ["b"]], [["b"], ["a"]], True), (["G1"], "G1", False), (["G1"], {"G1": 1}, False)])
def test_rank_set(expected, actual, same):
    assert ok("rank_set", expected, actual) is same


def test_rank_set_slice_reads_the_top_three_only():
    genes = {"genes": ["G2", "G1", "G3", "G9"]}
    assert golden.check_field(FieldRule(path="genes[0:3]", rule="rank_set", value=["G1", "G2", "G3"]), genes).ok
    assert not golden.check_field(FieldRule(path="genes[0:4]", rule="rank_set", value=["G1", "G2", "G3"]), genes).ok


def test_rank_set_slice_past_the_end_is_short_and_fails():
    assert not golden.check_field(FieldRule(path="genes[0:3]", rule="rank_set", value=["G1", "G2", "G3"]), {"genes": ["G1", "G2"]}).ok


def test_index_and_nested_paths():
    doc = {"diseases": ["D4", "D5"], "a": {"b": [{"c": 7}]}}
    assert golden.check_field(FieldRule(path="diseases[0]", rule="exact", value="D4"), doc).ok
    assert golden.check_field(FieldRule(path="a.b[0].c", rule="exact", value=7), doc).ok
    assert not golden.check_field(FieldRule(path="diseases[5]", rule="exact", value="D4"), doc).ok


# ---- whole cases ----------------------------------------------------------------------------------------------------------------------------------------
OUTPUT = {"genes": ["G2", "G1", "G3", "G9"], "calibrated_confidence": 0.5, "diseases": ["D4"]}


def make_case(output_hash=None, fields=None) -> GoldenCase:
    expected = {}
    if output_hash is not None:
        expected["output_hash"] = output_hash
    expected["fields"] = fields if fields is not None else [{"path": "genes[0:3]", "rule": "rank_set", "value": ["G1", "G2", "G3"]},
                                                            {"path": "calibrated_confidence", "rule": "abs_tol", "value": 0.5, "abs_tol": 1e-9}]
    return GoldenCase.model_validate(h.case(expected=expected))


def test_hash_match_is_identical_without_looking_at_fields():
    result = golden.compare_case(make_case(sha256_hex(OUTPUT), fields=[{"path": "diseases[0]", "rule": "exact", "value": "WRONG"}]), OUTPUT)
    assert result.identical and result.hash_match is True and result.fields == ()


def test_sha256_prefix_is_accepted():
    assert golden.compare_case(make_case("sha256:" + sha256_hex(OUTPUT)), OUTPUT).hash_match is True


def test_hash_mismatch_falls_back_to_field_rules():
    result = golden.compare_case(make_case("SYNTHETIC-HASH-0001"), OUTPUT)
    assert result.identical and result.within_tolerance_only and len(result.fields) == 2


def test_a_tolerated_float_change_is_identical_within_tolerance():
    moved = {**OUTPUT, "calibrated_confidence": 0.5 + 5e-10}
    result = golden.compare_case(make_case(sha256_hex(OUTPUT)), moved)
    assert result.identical and result.within_tolerance_only


def test_a_field_outside_tolerance_is_changed():
    moved = {**OUTPUT, "calibrated_confidence": 0.51}
    result = golden.compare_case(make_case("SYNTHETIC-HASH-0001"), moved)
    assert not result.identical and [f.ok for f in result.fields] == [True, False]


def test_a_changed_set_is_changed():
    moved = {**OUTPUT, "genes": ["G2", "G1", "G7", "G3"]}
    assert not golden.compare_case(make_case("SYNTHETIC-HASH-0001"), moved).identical


def test_hash_only_case_with_a_different_output_is_changed():
    case = GoldenCase.model_validate(h.case(expected={"output_hash": sha256_hex(OUTPUT)}))
    assert not golden.compare_case(case, {**OUTPUT, "diseases": ["D5"]}).identical
    assert golden.compare_case(case, OUTPUT).identical


def test_output_that_cannot_be_hashed_is_changed():
    case = GoldenCase.model_validate(h.case(expected={"output_hash": sha256_hex(OUTPUT)}))
    result = golden.compare_case(case, {"x": float("nan")})
    assert not result.identical and "cannot be hashed" in result.note


def test_key_order_does_not_change_the_hash_match():
    reordered = dict(reversed(list(OUTPUT.items())))
    assert golden.compare_case(make_case(sha256_hex(OUTPUT)), reordered).hash_match is True


def test_compare_manifest_counts_a_missing_output_as_changed():
    manifest = GoldenManifest.model_validate(h.manifest([h.case(), h.case(case_id="SYN-002")]))
    results = golden.compare_manifest(manifest, {"SYN-001": OUTPUT})
    assert [r.identical for r in results] == [True, False]
    assert results[1].note == "no actual output for this case"


# ---- the diff and the measurement ---------------------------------------------------------------------------------------------------------------
def test_golden_diff_counts():
    results = [golden.CaseResult("a", True, True), golden.CaseResult("b", False, False), golden.CaseResult("c", False, False),
               golden.CaseResult("d", False, None)]
    diff = golden.golden_diff(results, {"b": "data pin", "c": "unattributable"})
    assert (diff.identical, diff.changed_attributed, diff.changed_unattributed) == (1, 1, 2)


def test_a_change_with_no_attribution_is_unattributed():
    assert golden.golden_diff([golden.CaseResult("a", False, False)]).changed_unattributed == 1


@pytest.mark.parametrize(("diff", "ran", "approved", "status", "reason"), [
    ((3, 0, 0), False, True, "NOT_RUN", "NOT_RUN"), ((3, 0, 1), True, True, "FAIL", None), ((3, 1, 0), True, False, "NOT_RUN", "SNAPSHOT_UNAPPROVED"),
    ((3, 1, 0), True, True, "PASS", None), ((3, 0, 0), True, False, "PASS", None)])
def test_golden_measurement(diff, ran, approved, status, reason):
    m = golden.golden_measurement(GoldenDiff(identical=diff[0], changed_attributed=diff[1], changed_unattributed=diff[2]), ran, approved, {"p": "1"})
    assert (m.criterion_id, m.status, m.reason_code, m.pins) == ("SL10-GOLDEN", status, reason, {"p": "1"})


# ---- the explicit update record -------------------------------------------------------------------------------------------------------------------
GOOD = dict(old_hash="a" * 64, new_hash="b" * 64, approvers=["owner", "second-reviewer"], reason="the ontology release changed", update_commit="c2",
            code_commit="c1")


def test_update_refusals_clear():
    assert golden.update_refusals(**GOOD) == []


@pytest.mark.parametrize(("change", "fragment"), [({"approvers": []}, "approver"), ({"approvers": ["", " "]}, "approver"), ({"reason": ""}, "reason"),
                                                  ({"reason": "  "}, "reason"), ({"new_hash": "a" * 64}, "unchanged"),
                                                  ({"new_hash": "sha256:" + "a" * 64}, "unchanged"),
                                                  ({"update_commit": "c1"}, "apart from the code"), ({"update_commit": ""}, "apart from the code"),
                                                  ({"approvers": ["owner"], "min_approvers": 2}, "2 distinct")])
def test_update_refusals(change, fragment):
    problems = golden.update_refusals(**{**GOOD, **change})
    assert any(fragment in p for p in problems), problems


def test_two_named_approvers_must_be_distinct():
    assert golden.update_refusals(**{**GOOD, "approvers": ["owner", "owner"], "min_approvers": 2})


def test_apply_update_returns_a_new_case_and_leaves_the_old():
    old = make_case("SYNTHETIC-HASH-0001")
    new = golden.apply_update(old, "d" * 64, None, ["owner", "second-reviewer"], "the ontology release changed", "2026-12-24", "c2", "c1")
    assert new.expected.output_hash == "d" * 64 and old.expected.output_hash == "SYNTHETIC-HASH-0001"
    assert new.approved_on == "2026-12-24" and new.approved_by == ["owner", "second-reviewer"]
    assert new.expected.fields == old.expected.fields


def test_apply_update_in_the_commit_under_test_is_refused():
    with pytest.raises(ValueError, match="apart from the code"):
        golden.apply_update(make_case("SYNTHETIC-HASH-0001"), "d" * 64, None, ["owner"], "why", "2026-12-24", "c1", "c1")


def test_apply_update_with_nothing_to_change_is_refused():
    with pytest.raises(ValueError, match="nothing to update"):
        golden.apply_update(make_case("SYNTHETIC-HASH-0001"), None, None, ["owner"], "why", "2026-12-24", "c2", "c1")


def test_apply_update_can_replace_field_rules():
    fields = [rule("exact", "D9", path="diseases[0]")]
    new = golden.apply_update(make_case("SYNTHETIC-HASH-0001"), None, fields, ["owner"], "why", "2026-12-24", "c2", "c1")
    assert [f.path for f in new.expected.fields] == ["diseases[0]"]


# ---- attribution -----------------------------------------------------------------------------------------------------------------------------------------
def delta(**over):
    base = {"changed": [{"resource": "hpo", "from_pin": "A", "to_pin": "B"}], "minimal_sets": [[{"resource": "hpo"}]], "necessary_pins": ["hpo"],
            "code_only_replay": "same", "unattributable": [], "integrity": "reproduced"}
    base.update(over)
    return base


@pytest.mark.parametrize(("d", "cause"), [
    (delta(), "data pin"), (delta(code_only_replay="flipped", minimal_sets=[]), "code"), (delta(code_only_replay="flipped"), "unattributable"),
    (delta(minimal_sets=[]), "unattributable"), (delta(integrity="mismatch"), "unattributable"), (delta(integrity="not_run"), "unattributable"),
    (delta(unattributable=["case x"]), "unattributable"), (None, "unattributable"), ("not a delta", "unattributable"), ({}, "unattributable")])
def test_attribution_rules(d, cause):
    assert attribute_change(d).cause == cause


def test_attribution_by_resource_kind():
    kinds = {"model_weights": "model", "calibration_index": "calibration"}
    assert attribute_change(delta(minimal_sets=[[{"resource": "model_weights"}]]), kinds).cause == "model"
    assert attribute_change(delta(minimal_sets=[[{"resource": "calibration_index"}]]), kinds).cause == "calibration"
    assert attribute_change(delta(minimal_sets=[[{"resource": "model_weights"}, {"resource": "hpo"}]]), kinds).cause == "unattributable"
    assert attribute_change(delta(), {"hpo": "weather"}).cause == "unattributable"


def test_attribution_accepts_plain_resource_names():
    assert attribute_change(delta(minimal_sets=[["hpo"]])).cause == "data pin"


def test_the_float_edge_values_are_real():
    assert math.isclose(0.1 + 0.2, 0.3) and 0.1 + 0.2 != 0.3
