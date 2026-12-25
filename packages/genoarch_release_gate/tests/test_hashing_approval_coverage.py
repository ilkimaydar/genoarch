"""Digest function (TH11), approval of golden changes (D-SL10-3) and the R1 coverage decision (D-SL10-8)."""

from __future__ import annotations

import inspect

import pytest
from genoarch_qa import apply_update, evaluate, load_registry
from genoarch_qa.models import FieldRule
from genoarch_release_gate import (
    DEFAULT_SETTINGS,
    GateSettings,
    approve_update,
    changes_approved,
    coverage_report,
    digest,
    distinct_approvers,
    judge_update,
    registry_for_gate,
    with_prefix,
)
from genoarch_schema.canonical import sha256_hex

from ._helpers import t1_case

SAMPLES = [None, True, 1, 1.0, 0.1, "text", [1, 2.5, "x"], {"b": 1, "a": [True, None]}, {"é": "ü", "𝒳": 1e21, "z": -0.0}]


@pytest.mark.parametrize("value", SAMPLES)
def test_digest_equals_the_schema_function_on_json_values(value):
    """TH11: the dag hasher and the schema function that the golden comparison uses agree on every JSON value this package hashes."""
    assert digest(value) == sha256_hex(value)


def test_digest_is_64_hex_and_prefix_is_added_once():
    h = digest({"a": 1})
    assert len(h) == 64 and set(h) <= set("0123456789abcdef")
    assert with_prefix(h) == "sha256:" + h and with_prefix(with_prefix(h)) == "sha256:" + h


def test_digest_refuses_nan():
    with pytest.raises(ValueError):
        digest({"x": float("nan")})


def test_integer_and_integral_float_hash_alike():
    assert digest(1) == digest(1.0)


# ---------------------------------------------------------------------------------------------------------------- approvals (D-SL10-3)
NEW = [FieldRule(path="disease", rule="exact", value="D2")]


def _ask(approvers, settings=DEFAULT_SETTINGS, reason="the ontology moved", update="c-b", code="c-a"):
    return approve_update(t1_case(), None, NEW, approvers, reason, "2026-12-25", update, code, settings)


def test_one_approver_is_not_enough_by_default():
    updated, outcome = _ask(["owner"])
    assert updated is None and outcome.status == "SNAPSHOT_UNAPPROVED"
    assert outcome.message.startswith("Release not decided: criterion SL10-GOLDEN has no valid measurement") and "(SNAPSHOT_UNAPPROVED)" in outcome.message
    assert outcome.resolved_by and "second approver" in outcome.resolved_by
    assert outcome.label == "DEFAULT_ASSUMED" and outcome.decision_id == "D-SL10-3"


def test_two_distinct_approvers_update_the_case_and_the_old_case_is_untouched():
    old = t1_case()
    updated, outcome = approve_update(old, None, NEW, ["second-reviewer", "owner"], "the ontology moved", "2026-12-25", "c-b", "c-a")
    assert outcome.status == "APPROVED" and updated is not None
    assert updated.expected.fields[0].value == "D2" and old.expected.fields[0].value == "D1"
    assert updated.approved_by == ["owner", "second-reviewer"] and updated.approved_on == "2026-12-25"


def test_another_setting_changes_the_outcome():
    """DEFAULT_ASSUMED D-SL10-3: with min_approvers 1 the same request that was unapproved is approved."""
    assert _ask(["owner"])[1].status == "SNAPSHOT_UNAPPROVED"
    updated, outcome = _ask(["owner"], GateSettings(min_approvers=1))
    assert outcome.status == "APPROVED" and updated is not None


def test_repeated_blank_and_case_variant_names_count_once():
    assert distinct_approvers(["Owner", "owner", " owner ", "", "  ", "Second"]) == ("Owner", "Second")
    assert _ask(["owner", "OWNER", " "])[1].status == "SNAPSHOT_UNAPPROVED"


def test_update_in_the_commit_under_test_is_refused():
    updated, outcome = _ask(["owner", "second-reviewer"], update="same", code="same")
    assert updated is None and outcome.status == "REFUSED" and any("commit" in p for p in outcome.problems)


@pytest.mark.parametrize("reason", ["", "   "])
def test_a_missing_reason_is_refused(reason):
    updated, outcome = _ask(["owner", "second-reviewer"], reason=reason)
    assert updated is None and outcome.status == "REFUSED" and any("reason" in p for p in outcome.problems)


def test_an_unchanged_value_and_an_empty_request_are_refused():
    same = [FieldRule(path="disease", rule="exact", value="D1")]
    assert approve_update(t1_case(), None, same, ["owner", "second-reviewer"], "r", "2026-12-25", "c-b", "c-a")[1].status == "REFUSED"
    updated, outcome = approve_update(t1_case(), None, None, ["owner", "second-reviewer"], "r", "2026-12-25", "c-b", "c-a")
    assert updated is None and outcome.status == "REFUSED"


def test_judge_update_unchanged_override_and_changes_approved():
    assert judge_update("a" * 64, "a" * 64, ["owner", "x"], "r", "b", "a", unchanged=False).status == "APPROVED"
    ok = judge_update("a" * 64, "b" * 64, ["owner", "x"], "r", "b", "a")
    bad = judge_update("a" * 64, "b" * 64, ["owner"], "r", "b", "a")
    assert changes_approved([ok]) and not changes_approved([ok, bad]) and not changes_approved([])


def test_gap_evidence_genoarch_qa_defaults_to_one_approver():
    """The gap this module fills: the sibling's own default is 1 approver, the spec's recommended default for D-SL10-3 is two."""
    assert inspect.signature(apply_update).parameters["min_approvers"].default == 1
    assert DEFAULT_SETTINGS.min_approvers == 2


@pytest.mark.parametrize("kwargs", [{"min_approvers": 0}, {"accuracy_before_e0b": "x"}, {"reference_date_rule": "x"}, {"r1_without_test": "x"}])
def test_settings_refuse_unknown_values(kwargs):
    with pytest.raises(ValueError):
        GateSettings(**kwargs)


# ------------------------------------------------------------------------------------------------------------- coverage (D-SL10-8)
def test_coverage_counts_the_rows_without_a_test():
    registry = load_registry()
    report = coverage_report(registry, "R1")
    assert report.total == sum(1 for c in registry.criteria if c.target == "R1")
    assert report.with_test + len(report.without_test) == report.total
    assert all(not c.test_exists for c in registry.criteria if c.criterion_id in report.without_test)
    assert report.without_test == tuple(sorted(report.without_test)) and 0.0 < report.share_with_test < 1.0
    assert report.label == "DEFAULT_ASSUMED" and report.decision_id == "D-SL10-8"


def test_the_default_keeps_every_row_and_the_other_value_changes_the_output():
    registry = load_registry()
    assert registry_for_gate(registry) is registry
    accepted = registry_for_gate(registry, GateSettings(r1_without_test="accept_without_test"))
    dropped = {c.criterion_id for c in registry.criteria} - {c.criterion_id for c in accepted.criteria}
    assert dropped == set(coverage_report(registry, "R1").without_test)
    pins = {"hpo": "x"}
    keep = evaluate(registry_for_gate(registry), "R1", "R1-x", pins, [])
    skip = evaluate(accepted, "R1", "R1-x", pins, [])
    assert len(skip.rows) == len(keep.rows) - len(dropped)


def test_an_empty_target_has_zero_share():
    assert coverage_report(load_registry(), "R9").share_with_test == 0.0
