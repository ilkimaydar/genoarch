"""The policy lint (AT1) and the demo-case record: every rule has a clean case and a mutated one that the lint names."""

from __future__ import annotations

import copy
import json

import pytest
from genoarch_schema import CaseSpec
from genoarch_training import DemoCase, DemoCaseError, lint_envelope, load_demo_case, parse_demo_case, spec_hash_of
from genoarch_training.policy import LINT_RULES, Problem, load_policy, walk

from ._helpers import DEMO_DIR, load

CASE_FILES = sorted(DEMO_DIR.glob("demo_case_SYNTH-*.synthetic.json"))
AT_SIGN = "@"  # built from pieces so no address-shaped text sits in this file

MUTATIONS = [
    ("DC-01", lambda e: e.update({"extra_key": 1})),
    ("DC-02", lambda e: e.update({"_label": "Example"})),
    ("DC-02", lambda e: e.pop("_label")),
    ("DC-03", lambda e: e.update({"case_id": "REAL-0001"})),
    ("DC-04", lambda e: e["known_answer"].update({"patient_name": "x"})),
    ("DC-04", lambda e: e["attribution"].append({"mrn": "x"})),  # a forbidden key nested in a list is found too
    ("DC-05", lambda e: e["case_spec"].update({"clinical_text": "x"})),
    ("DC-06", lambda e: e["case_spec"]["present_phenotypes"].append("HP:12")),
    ("DC-07", lambda e: e["known_answer"].update({"basis": "seen 2019-11-12"})),
    ("DC-08", lambda e: e.update({"accuracy_claims_allowed": True})),
    ("DC-08", lambda e: e.update({"use": "benchmark"})),
    ("DC-08", lambda e: e["circularity"].update({"step1": "independent"})),
    ("DC-09", lambda e: e["case_spec"]["present_phenotypes"].append("HP:0000001")),
    ("DC-10", lambda e: e["overlap_check"].update({"passed": False})),
    ("DC-11", lambda e: e["attribution"].append("write to a" + AT_SIGN + "b.example")),
    ("DC-12", lambda e: e.update({"kind": "B_published_phenopacket"})),
    ("DC-12", lambda e: e.update({"kind": "C_spiked_genotype"})),
    ("DC-13", lambda e: e.update({"ui_banner": "Example"})),
]


def test_there_are_shipped_cases():
    assert len(CASE_FILES) >= 3


@pytest.mark.parametrize("path", CASE_FILES, ids=lambda p: p.name)
def test_every_shipped_case_lints_clean_and_round_trips(path):
    raw = load(path)
    assert lint_envelope(raw) == []
    case = load_demo_case(path)
    assert case.to_dict() == raw
    assert raw["_label"].startswith("SYNTHETIC") and raw["accuracy_claims_allowed"] is False and raw["use"] == "workflow_demo_only"
    assert list(raw)[0] == "_label"  # the label is the first key of the file


def test_every_lint_rule_has_a_negative_test():
    assert {rule for rule, _ in MUTATIONS} == set(LINT_RULES)


@pytest.mark.parametrize("rule,mutate", MUTATIONS, ids=[f"{r}-{i}" for i, (r, _) in enumerate(MUTATIONS)])
def test_a_mutated_case_is_rejected_with_the_rule_named(rule, mutate):
    env = copy.deepcopy(load(CASE_FILES[0]))
    mutate(env)
    found = lint_envelope(env)
    assert rule in {p.rule for p in found}
    with pytest.raises(DemoCaseError) as info:
        parse_demo_case(env)
    assert any(p.rule == rule for p in info.value.problems)


@pytest.mark.parametrize("bad", [None, [], "text", 3, {}])
def test_the_lint_never_raises_on_malformed_input(bad):
    assert isinstance(lint_envelope(bad), list) and lint_envelope(bad)


def test_a_problem_names_a_rule_and_a_path_but_never_the_value():
    env = copy.deepcopy(load(CASE_FILES[0]))
    sentinel = "SENTINEL-VALUE-12345"
    env["known_answer"]["patient_name"] = sentinel
    text = " ".join(str(p) for p in lint_envelope(env))
    assert "patient_name" in text and sentinel not in text
    with pytest.raises(DemoCaseError) as info:
        parse_demo_case(env)
    assert sentinel not in str(info.value)


def test_typed_contract_rejects_what_the_lint_does_not_cover():
    env = copy.deepcopy(load(CASE_FILES[0]))
    env["generator"]["seed"] = "not a number"
    with pytest.raises(DemoCaseError) as info:
        parse_demo_case(env)
    assert info.value.problems[0].rule == "DC-00"
    with pytest.raises(ValueError):
        DemoCase.model_validate({**load(CASE_FILES[0]), "spec_hash": "sha256:" + "0" * 64})


def test_spec_hash_is_the_canonical_hash_of_the_case_spec():
    raw = load(CASE_FILES[0])
    assert spec_hash_of(raw["case_spec"]) == raw["spec_hash"]
    shuffled = dict(reversed(list(raw["case_spec"].items())))
    assert spec_hash_of(shuffled) == raw["spec_hash"]  # key order does not matter


def test_a_demo_case_maps_onto_the_shared_case_spec_v2():
    case = load_demo_case(CASE_FILES[0])
    v2 = case.to_case_spec_v2()
    assert isinstance(v2, CaseSpec)
    assert sorted(v2.present_phenotypes) == sorted(case.case_spec.present_phenotypes) and v2.absent_phenotypes == case.case_spec.absent_phenotypes
    assert v2.spec_hash().startswith("sha256:") and v2.case_id.startswith("case_")


def test_walk_finds_keys_inside_lists():
    assert [path for path, key, _ in walk({"a": [{"b": 1}]}) if key == "b"] == ["/a[0]/b"]


def test_policy_file_is_labelled_and_lists_the_forbidden_keys():
    policy = load_policy()
    assert policy["_label"].startswith("DRAFT") and "patient_name" in policy["forbidden_keys"] and policy["kinds"]["A_profile_sample"]["min_annotations"] == 30
    assert isinstance(Problem("DC-01", "/x", "m"), Problem) and str(Problem("DC-01", "/x", "m")) == "DC-01 /x: m"


def test_the_policy_file_equals_the_spec_example_when_the_spec_dir_is_given(spec_root):
    assert load_policy() == json.loads((spec_root / "SL11_examples" / "synthetic_case_policy.json").read_text(encoding="utf-8"))
