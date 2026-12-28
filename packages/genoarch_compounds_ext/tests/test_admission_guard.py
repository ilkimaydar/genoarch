"""Admission (SB10-02), the output-class guard and the known-bad fixtures (SB10-04); gates G02 to G14 on SYNTHETIC fixtures."""

import copy
from dataclasses import replace

import pytest
from genoarch_compounds_ext import admission, defaults, gates, guard, registry, vocab

from .helpers import FULL, ON, PINS, exposure_case, leak_strings, load

ADM = load("sb10_admission_cases.synthetic.json")
BAD = load("sb10_bad_outputs.synthetic.json")
REF = load("sb10_outputs.synthetic.json")["outputs"]


@pytest.mark.parametrize("case", ADM["cases"], ids=[c["id"] for c in ADM["cases"]])
def test_admission_cases_of_the_spec_fixture(case):
    seen = admission.run_case(case, ADM)
    for key, value in case["expect"].items():
        assert seen[key] == value, (case["id"], key)


def test_admission_event_rows_hold_ids_only():
    case = next(c for c in ADM["cases"] if c["id"] == "C06")
    state = admission.RunState.model_validate(ADM["base_run_state"])
    cfg = admission.AdmissionConfig(deny_list=tuple(ADM["deny_list"]), hazard_withheld=tuple(ADM["hazard_withheld"]))
    result = admission.admit(case["request"], state, cfg, purpose_ok=True)
    assert len(result.events) == 1 and set(result.events[0]["detail"]) == {"stage", "rule_id", "target_id", "library_id"}
    assert not any(c in str(result.as_dict()) for c in ADM["canaries"])


def test_hazard_rule_off_keeps_the_held_back_id():
    """Decision OD-023: another value of the setting changes the working set (the default withholds)."""
    case = next(c for c in ADM["cases"] if c["id"] == "C18")
    assert admission.run_case(case, ADM)["working_set"] == ["SYN-CPD-0001"]
    other = admission.run_case(case, ADM, replace(defaults.DEFAULTS, hazard_rule="off"))
    assert other["working_set"] == ["SYN-CPD-0001", "SYN-CPD-0005"] and other["withheld_n"] == 0


def test_drugcentral_key_is_refused_by_default_and_accepted_when_the_decision_changes():
    state = admission.RunState.model_validate(ADM["base_run_state"])
    request = {"stage": "compound_profile", "drugcentral_id": "SYN-DC-1"}
    assert admission.admit(request, state, purpose_ok=True).code == "DRUGCENTRAL_ID_NOT_ACCEPTED"
    assert admission.admit(request, state, purpose_ok=True, settings=replace(defaults.DEFAULTS, drugcentral_ids="accepted")).decision == "ALLOWED"


def test_tolerant_upstream_shim_accepts_extra_fields():
    """VER16-08: a real upstream record carries fields that the shim does not read; it must not be rejected."""
    doc = copy.deepcopy(ADM["base_run_state"])
    doc["s09"]["unrelated_field"] = {"nested": [1, 2, 3]}
    doc["s11"]["another_field"] = "x"
    assert admission.admit({"stage": "compound_profile"}, admission.RunState.model_validate(doc), purpose_ok=True).decision == "ALLOWED"


def test_admission_errors_do_not_repeat_the_input():
    with pytest.raises(Exception) as err:
        admission.RunState.model_validate({"s09": {"accession": ["SYN-CANARY-NAME-1"] * 2, "verdict": 5}})
    assert "SYN-CANARY-NAME-1" not in str(err.value)


def test_known_bad_fixtures_are_all_rejected_with_their_code():
    results = guard.run_known_bad(BAD["cases"], REF, leak_strings())
    assert len(results) == 37
    missed = [r for r in results if not r["rejected"]]
    assert not missed, missed


def test_reference_outputs_pass_the_guard():
    for name, out in REF.items():
        assert guard.validate_output(guard.view_of(name), out, leak_strings()) == [], name


def test_built_outputs_pass_the_guard_and_the_typed_models():
    from genoarch_compounds_ext import contract, exposure

    inp, compounds, _a, _l = exposure_case()
    for build, model in ((exposure.build_14a, contract.Out14a), (exposure.build_12a, contract.Out12a)):
        out = build(inp, compounds, pins=PINS, settings=FULL)
        assert guard.validate_output(out["view"], out, leak_strings()) == []
        model.model_validate(out)


def test_positive_probes_are_caught_and_negatives_pass():
    for family, items in guard.positives().items():
        for item in items:
            assert guard.lint_hits(item), (family, len(item))
    for item in guard.negatives():
        assert not guard.lint_hits(item), item


def test_probe_caught_in_a_random_template_of_each_kind():
    keys = [k for k in sorted(registry.TEMPLATES) if k not in registry.DOCUMENTATION_ONLY]
    phrases = [p for items in guard.positives().values() for p in items]
    assert len(keys) >= 20
    caught = sum(1 for i in range(20) if guard.lint_hits(registry.TEMPLATES[keys[i]] + " " + phrases[i % len(phrases)]))
    assert caught == 20


def test_forbidden_key_anywhere_in_an_output_is_found():
    out = copy.deepcopy(REF["14a_base"])
    out["compounds"][0]["exposure"][vocab.FORBIDDEN_KEYS[0]] = 1
    assert guard.forbidden_key_paths(out)
    assert ("forbidden_key", "$.compounds[0].exposure." + vocab.FORBIDDEN_KEYS[0]) in guard.validate_output("14a", out, leak_strings())


def test_gate_rows_on_the_fixtures():
    result = gates.run_gates(ADM, BAD, REF, leak_strings=leak_strings())
    assert result["counts"][gates.FAIL] == 0
    assert result["counts"][gates.NOT_RUN] > 0
    assert result["release_decision"] == "ABSTAINED_NO_DECISION"
    assert {r["gate"] for r in result["rows"]} >= {"G01", "G02", "G05", "G06", "G07", "G08", "G13", "G14"}


def test_release_decision_rule():
    ok = [{"status": gates.PASS}]
    assert gates.release_decision(ok) == "NO_BLOCKING_RESULT"
    assert gates.release_decision(ok + [{"status": gates.NOT_RUN}]) == "ABSTAINED_NO_DECISION"
    assert gates.release_decision(ok + [{"status": gates.NOT_RUN}, {"status": gates.FAIL}]) == "HOLD"


def test_missing_fixture_makes_its_gates_not_run():
    result = gates.run_gates(None, None, {})
    assert result["counts"][gates.FAIL] == 0
    assert any(r["status"] == gates.NOT_RUN and r["gate"] == "G02" for r in result["rows"])


def test_expected_notice_is_the_registered_one():
    assert guard.expected_notice("12b") == registry.TEMPLATES["notices.compound_profile"]
    assert guard.expected_notice("14a") == registry.notice_for("14a")
    assert ON.share_alike_panel
