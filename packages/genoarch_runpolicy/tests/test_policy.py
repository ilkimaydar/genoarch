"""F6a: the run policy object and its hash (SX1 checks F6A-1.xx, SX1-12)."""
import copy
import hashlib
import json
import re

import pytest
from genoarch_runpolicy import RunPolicy, parse_policy
from pydantic import ValidationError

from .helpers import load_example

POL = load_example("run_policies.synthetic.json")
P = {name: RunPolicy.model_validate(raw) for name, raw in POL["policies"].items()}


def test_renaming_and_reordering_keep_the_hash():
    assert P["P1"].policy_hash == P["P1_renamed"].policy_hash  # F6A-1.01
    assert P["P1"].policy_name != P["P1_renamed"].policy_name


def test_different_budgets_give_different_hashes():
    assert len({P["P1"].policy_hash, P["P2"].policy_hash, P["P3"].policy_hash}) == 3  # F6A-1.02


@pytest.mark.parametrize(
    "mutate",
    [
        lambda q: q.__setitem__("carry_forward", False),
        lambda q: q["exclude"].__setitem__("resource_ids", []),
        lambda q: q["asof"].__setitem__("knowledge_asof", "2024-06-02"),
        lambda q: q["asof"].__setitem__("rule", "strictly_before"),
        lambda q: q["asof"]["resources"][0].__setitem__("required", False),
        lambda q: q["asof"]["resources"][1].__setitem__("allow_approximate", False),
        lambda q: q["exclude"].__setitem__("licence_classes", []),
        lambda q: q.__setitem__("alpha", "0.20"),
    ],
)
def test_changing_any_hashed_field_changes_the_hash(mutate):
    raw = copy.deepcopy(POL["policies"]["P1"])
    mutate(raw)
    assert RunPolicy.model_validate(raw).policy_hash != P["P1"].policy_hash  # F6A-1.m1 to m5, and three more


def test_the_hash_is_64_lower_case_hex_characters():
    assert re.fullmatch(r"[0-9a-f]{64}", P["P1"].policy_hash)  # F6A-1.03


def _reference_hash(raw):
    """The hash as the SX1 reference model computes it, with the standard library only: an independent check of the canonical JSON."""
    body = copy.deepcopy(raw)
    body.pop("policy_name", None)
    asof = body.get("asof")
    if asof:
        asof["resources"] = sorted(asof.get("resources", []), key=lambda r: r["resource_id"])
        asof.setdefault("rule", "on_or_before")
    ex = body.get("exclude") or {"resource_ids": [], "licence_classes": []}
    body["exclude"] = {"resource_ids": sorted(set(ex.get("resource_ids", []))), "licence_classes": sorted(set(ex.get("licence_classes", [])))}
    body["carry_forward"] = bool(body.get("carry_forward", False))
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()


@pytest.mark.parametrize("name", sorted(POL["policies"]))
def test_the_hash_equals_an_independent_standard_library_computation(name):
    assert P[name].policy_hash == _reference_hash(POL["policies"][name])


def test_absent_and_null_asof_hash_alike_and_false_approximate_equals_absent():
    base = {"alpha": "0.10", "exclude": {"resource_ids": [], "licence_classes": []}, "carry_forward": False}
    assert RunPolicy.model_validate(base).policy_hash == RunPolicy.model_validate(dict(base, asof=None)).policy_hash
    with_flag = {"knowledge_asof": "2024-06-01", "resources": [{"resource_id": "HPO", "required": True, "allow_approximate": False}]}
    without = {"knowledge_asof": "2024-06-01", "resources": [{"resource_id": "HPO", "required": True}]}
    assert RunPolicy.model_validate(dict(base, asof=with_flag)).policy_hash == RunPolicy.model_validate(dict(base, asof=without)).policy_hash


def test_duplicate_exclusions_collapse_and_the_default_rule_is_written_out():
    exclude = {"resource_ids": ["B", "A", "A"], "licence_classes": ["C", "C"]}
    raw = {"alpha": "0.10", "asof": {"knowledge_asof": "2024-06-01", "resources": []}, "exclude": exclude}
    body = RunPolicy.model_validate(raw).normalised()
    assert body["exclude"] == {"licence_classes": ["C"], "resource_ids": ["A", "B"]}
    assert body["asof"]["rule"] == "on_or_before" and body["carry_forward"] is False


@pytest.mark.parametrize(
    ("patch", "rule"),
    [
        ({"asof": {"knowledge_asof": "2024-13-01", "resources": []}}, "POL-01"),
        ({"asof": {"knowledge_asof": "2024-6-1", "resources": []}}, "POL-01"),
        ({"asof": {"knowledge_asof": "2024-06-01", "resources": [{"resource_id": "A", "required": True}, {"resource_id": "A", "required": False}]}}, "POL-02"),
        ({"alpha": "0.5x"}, "POL-03"),
        ({"alpha": "0.0"}, "POL-03"),
        ({"alpha": "1.5"}, "POL-03"),
        ({"alpha": 0.1}, ""),
        ({"policy_name": "   "}, "POL-04"),
        ({"policy_name": "x" * 81}, "POL-04"),
        ({"policy_name": "bad\nname"}, "POL-04"),
        ({"asof": {"knowledge_asof": "2024-06-01", "resources": [{"resource_id": "HPO", "required": True}]}, "exclude": {"resource_ids": ["HPO"]}}, "POL-05"),
        ({"exclude": {"licence_classes": ["Z"]}}, ""),
        ({"asof": {"knowledge_asof": "2024-06-01", "rule": "after", "resources": []}}, ""),
        ({"asof": {"knowledge_asof": "2024-06-01", "resources": [{"resource_id": "../x", "required": True}]}}, ""),
        ({"asof": {"knowledge_asof": "2024-06-01", "resources": [{"resource_id": "A", "required": "yes"}]}}, ""),
        ({"carry_forward": "no"}, ""),
        ({"surprise": 1}, ""),
    ],
)
def test_every_validation_rule_has_a_negative_test(patch, rule):
    raw = dict({"alpha": "0.10"}, **patch)
    with pytest.raises(ValidationError) as caught:
        RunPolicy.model_validate(raw)
    assert rule in str(caught.value)


def test_a_validation_error_does_not_repeat_the_rejected_input():
    with pytest.raises(ValidationError) as caught:
        RunPolicy.model_validate({"alpha": "SECRET-LOOKING-NOT-AN-ALPHA"})
    assert "SECRET-LOOKING-NOT-AN-ALPHA" not in str(caught.value)


def test_a_non_preset_alpha_is_storable_but_not_a_preset():
    assert RunPolicy.model_validate({"alpha": "0.01"}).alpha == "0.01"  # dispatch refuses it unless free alpha is on (see test_budget)


def test_the_policy_is_immutable_and_parse_policy_passes_a_policy_through():
    with pytest.raises(ValidationError):
        P["P1"].alpha = "0.20"
    assert parse_policy(P["P1"]) is P["P1"]
    assert parse_policy(POL["policies"]["P1"]).policy_hash == P["P1"].policy_hash


def test_the_policy_carries_its_own_as_of_date():
    assert P["P1"].knowledge_asof == "2024-06-01" and P["P3"].knowledge_asof is None
