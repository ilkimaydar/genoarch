"""Envelope, hashing, abstention wording and the scope lint."""

from __future__ import annotations

import pytest
from genoarch_routing import ALL_REASONS, RESOLVES_WITH, TEMPLATES, RoutingError, envelope, make_abstention, scope_lint, seal, verify_hash

from ._helpers import S08, SB7, load


def test_every_abstention_in_the_examples_equals_the_template_output():
    denied = load(SB7, "8d_denied.synthetic.json")["abstention"]
    assert make_abstention("consent_missing", {"live_attestations": 0}) == denied
    small = load(SB7, "8e_output_small.synthetic.json")["abstention"]
    assert make_abstention("cohort_too_small", {"families": 11, "min_families": 30}, n=11, min=30) == small
    row = load(SB7, "8g_output.synthetic.json")["row_abstentions"]["m3"]
    assert make_abstention("insufficient_detail", {"missing_fields": 3}, fields="phenotype, inheritance, variant") == row
    s08_denied = load(S08, "example_denied.output.json")["abstention"]
    produced = make_abstention("consent_missing_export")
    assert (produced["detail"], produced["next_action"]) == (s08_denied["detail"], s08_denied["next_action"])
    s08_abstained = load(S08, "example_abstained.output.json")["abstention"]
    produced = make_abstention("no_nominated_candidate", {"n_candidates": 2, "n_with_case_level_item": 0}, n=2)
    assert (produced["detail"], produced["next_action"]) == (s08_abstained["detail"], s08_abstained["next_action"])
    assert produced["statistic"] == {"n_candidates": 2.0, "n_with_case_level_item": 0.0}


def test_statistics_are_floats_and_sorted():
    assert make_abstention("cohort_too_small", {"min_families": 30, "families": 4}, n=4, min=30)["statistic"] == {"families": 4.0, "min_families": 30.0}
    assert all(isinstance(v, float) for v in make_abstention("signoff_missing", {"unsigned": 3}, n=3)["statistic"].values())


def test_the_closed_resolves_with_list_has_one_token_per_reason_row():
    assert set(ALL_REASONS) == {row["reason"] for row in TEMPLATES.values()}
    assert all(token == token.lower() and " " not in token for token in RESOLVES_WITH)
    assert {"person_signoff", "new_attestation", "more_families", "fix_controls", "enter_outcome", "sender_detail", "first_run"} <= set(RESOLVES_WITH)


def test_an_unknown_template_is_an_error_and_names_nothing():
    with pytest.raises(RoutingError) as info:
        make_abstention("typo_reason")
    assert "typo_reason" not in str(info.value)


def test_envelope_rules():
    with pytest.raises(RoutingError):
        envelope("MAYBE")
    with pytest.raises(RoutingError):
        envelope("ABSTAINED")  # a refusal carries its abstention
    with pytest.raises(RoutingError):
        envelope("ANSWERED", abstention=make_abstention("no_baseline_run"))
    with pytest.raises(RoutingError):
        envelope("ANSWERED", cascade_status="DENIED")
    out = envelope("ANSWERED", pins=[], knowledge_asof=None, extra_field=1)
    assert {"status", "cascade_status", "abstention", "pins", "knowledge_asof", "notice", "extra_field"} <= set(out)
    assert "Research use only" in out["notice"]


def test_seal_is_deterministic_and_tamper_evident():
    base = envelope("ANSWERED", counts={"a": 1})
    one, two = seal(base), seal(dict(base))
    assert one == two and verify_hash(one)
    assert not verify_hash(dict(one, status="DENIED"))
    assert not verify_hash(dict(one, counts={"a": 2}))
    assert seal(one) == one  # sealing a sealed output changes nothing
    assert verify_hash(dict(one, _label="SYNTHETIC header does not count"))


def test_the_hash_does_not_depend_on_key_order():
    a = seal({"status": "ANSWERED", "x": 1, "y": [1, 2]})
    b = seal({"y": [1, 2], "x": 1, "status": "ANSWERED"})
    assert a["output_hash"] == b["output_hash"]


def test_scope_lint_finds_each_class_and_walks_nested_lists_and_keys():
    assert scope_lint({"a": ["ok", {"b": "ACGTACGTACGTACGTACGTAC"}]}) == ["sequence_run"]
    assert scope_lint(["a", ["the dose is"]]) == ["dose_word"]
    assert scope_lint({"nested": [[{"k": "a " + "diag" + "nosis"}]]}) == ["forbidden_word"]
    assert scope_lint({"a dosing key": 1}) == ["dose_word"]  # keys are walked too
    assert set(scope_lint(["patient" + "-ready", "mg/kg"])) == {"forbidden_word", "dose_word"}
    assert scope_lint({"a": "research triage draft"}) == []
    assert scope_lint({"copied": "pathogenic", "x": "ok"}, skip_keys=["copied"]) == []


def test_no_template_wording_trips_the_scope_lint():
    assert scope_lint([row["detail"] + row["next_action"] for row in TEMPLATES.values()]) == []
