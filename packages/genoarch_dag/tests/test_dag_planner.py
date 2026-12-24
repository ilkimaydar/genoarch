"""Planner: closure, deterministic topological order, named cycles, partial plans."""
import dataclasses
import json

import pytest
from dag_helpers import add
from genoarch_dag import (
    ArtifactConflictError,
    CycleError,
    PlanError,
    SkipCode,
    StageRegistry,
    UnavailableInputsError,
    UnknownStageError,
    plan,
)


def reg_of(spec, credits=None):
    """spec: stage -> (requires, produces)."""
    reg = StageRegistry()
    for name, (requires, produces) in spec.items():
        add(reg, name, requires=requires, produces=produces, estimated_credits=(credits or {}).get(name, 0))
    return reg


def test_a_chain_is_ordered_producers_first_and_edges_name_their_source():
    reg = reg_of({"c": (["b_out"], ["c_out"]), "b": (["a_out"], ["b_out"]), "a": (["case_in"], ["a_out"])})
    p = plan(reg, ["c"], ["case_in"])
    assert p.order == ("a", "b", "c") and not p.skipped
    assert [(e.artifact, e.producer) for e in p.edges["a"]] == [("case_in", None)]
    assert [(e.artifact, e.producer) for e in p.edges["c"]] == [("b_out", "b")]


def test_a_diamond_orders_ties_alphabetically():
    reg = reg_of({"a": ([], ["a_out"]), "c": (["a_out"], ["c_out"]), "b": (["a_out"], ["b_out"]), "d": (["b_out", "c_out"], ["d_out"])})
    assert plan(reg, ["d"]).order == ("a", "b", "c", "d")


def test_independent_stages_come_out_alphabetically():
    reg = reg_of({"z": ([], ["z_out"]), "m": ([], ["m_out"]), "a": ([], ["a_out"])})
    assert plan(reg, ["z", "m", "a"]).order == ("a", "m", "z")


def test_only_the_closure_of_the_targets_is_planned():
    reg = reg_of({"a": ([], ["a_out"]), "b": (["a_out"], ["b_out"]), "x": ([], ["x_out"])})
    p = plan(reg, ["b"])
    assert p.order == ("a", "b") and p.targets == ("b",)


def test_duplicate_targets_collapse():
    assert plan(reg_of({"a": ([], ["a_out"])}), ["a", "a"]).targets == ("a",)


def test_unknown_or_missing_targets_are_refused():
    reg = reg_of({"a": ([], ["a_out"])})
    with pytest.raises(UnknownStageError):
        plan(reg, ["nope"])
    with pytest.raises(PlanError):
        plan(reg, [])


def test_a_two_stage_cycle_is_named():
    reg = reg_of({"a": (["b_out"], ["a_out"]), "b": (["a_out"], ["b_out"])})
    with pytest.raises(CycleError) as err:
        plan(reg, ["a"])
    assert err.value.cycle == ["a", "b", "a"]
    assert str(err.value) == "dependency cycle: a -> b -> a"


def test_a_stage_that_requires_its_own_output_is_a_cycle():
    reg = reg_of({"loop": (["loop_out"], ["loop_out"])})
    with pytest.raises(CycleError) as err:
        plan(reg, ["loop"])
    assert err.value.cycle == ["loop", "loop"]


def test_a_longer_cycle_is_rotated_to_start_at_its_smallest_stage():
    reg = reg_of({"c": (["b_out"], ["c_out"]), "a": (["c_out"], ["a_out"]), "b": (["a_out"], ["b_out"])})
    with pytest.raises(CycleError) as err:
        plan(reg, ["b"])
    assert err.value.cycle == ["a", "c", "b", "a"]


def test_a_cycle_outside_the_closure_is_not_reported():
    reg = reg_of({"x": (["y_out"], ["x_out"]), "y": (["x_out"], ["y_out"]), "z": ([], ["z_out"])})
    assert plan(reg, ["z"]).order == ("z",)


def test_a_cycle_upstream_of_a_target_is_reported():
    reg = reg_of({"x": (["y_out"], ["x_out"]), "y": (["x_out"], ["y_out"]), "t": (["x_out"], ["t_out"])})
    with pytest.raises(CycleError):
        plan(reg, ["t"])


def test_a_case_supplied_artifact_cuts_the_closure():
    reg = reg_of({"a": ([], ["a_out"]), "b": (["a_out"], ["b_out"])})
    p = plan(reg, ["b"], ["a_out"])
    assert p.order == ("b",) and p.edges["b"][0].producer is None


def test_an_artifact_both_supplied_and_produced_inside_the_plan_is_a_conflict():
    reg = reg_of({"a": ([], ["a_out"])})
    with pytest.raises(ArtifactConflictError):
        plan(reg, ["a"], ["a_out"])


def test_a_missing_input_skips_the_stage_and_says_why():
    reg = reg_of({"a": (["ext"], ["a_out"]), "ok": ([], ["ok_out"])})
    p = plan(reg, ["a", "ok"])
    assert p.order == ("ok",)
    (skip,) = p.skipped
    assert (skip.stage, skip.code, skip.missing, skip.origin_stage) == ("a", SkipCode.INPUT_UNAVAILABLE, ("ext",), "a")
    assert "'ext'" in skip.reason and "no registered stage produces it" in skip.reason


def test_a_skip_spreads_downstream_and_names_the_origin():
    reg = reg_of({"a": (["ext"], ["a_out"]), "b": (["a_out"], ["b_out"]), "c": (["b_out"], ["c_out"])})
    p = plan(reg, ["c"])
    assert p.order == () and [s.stage for s in p.skipped] == ["a", "b", "c"]
    assert [s.code for s in p.skipped] == [SkipCode.INPUT_UNAVAILABLE, SkipCode.UPSTREAM_SKIPPED, SkipCode.UPSTREAM_SKIPPED]
    assert {s.origin_stage for s in p.skipped} == {"a"}
    assert "'b'" in p.skipped[2].reason


def test_a_strict_plan_refuses_unavailable_inputs():
    reg = reg_of({"b": (["ext"], ["b_out"]), "a": (["ext"], ["a_out"])})
    with pytest.raises(UnavailableInputsError) as err:
        plan(reg, ["a", "b"], allow_partial=False)
    assert err.value.skipped == ["a", "b"]


@pytest.mark.parametrize("name", ["Bad", "has space", "", 5])
def test_available_names_are_validated(name):
    with pytest.raises(PlanError):
        plan(reg_of({"a": ([], ["a_out"])}), ["a"], [name])


def test_estimated_credits_count_runnable_stages_only():
    reg = reg_of({"a": ([], ["a_out"]), "b": (["ext"], ["b_out"]), "c": (["a_out"], ["c_out"])}, credits={"a": 2, "b": 50, "c": 3})
    assert plan(reg, ["a", "b", "c"]).estimated_credits == 5


def test_helper_lookups():
    reg = reg_of({"a": (["ext"], ["a_out"]), "b": ([], ["b_out"]), "c": (["b_out"], ["c_out"])})
    p = plan(reg, ["a", "c"])
    assert p.producers_of("c") == ("b",) and p.producers_of("b") == ()
    assert p.skip_for("a").code is SkipCode.INPUT_UNAVAILABLE and p.skip_for("c") is None


def test_plan_serialises_to_stable_json():
    reg = reg_of({"a": (["ext"], ["a_out"]), "b": ([], ["b_out"])})
    first, second = plan(reg, ["a", "b"]).to_dict(), plan(reg, ["b", "a"]).to_dict()
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)
    assert first["skipped"][0]["code"] == "input_unavailable"


def test_the_plan_does_not_depend_on_registration_order():
    spec = {"a": ([], ["a_out"]), "b": (["a_out"], ["b_out"]), "c": (["a_out"], ["c_out"]), "d": (["b_out", "c_out"], ["d_out"])}
    forward = plan(reg_of(spec), ["d"]).to_dict()
    backward = plan(reg_of(dict(reversed(list(spec.items())))), ["d"]).to_dict()
    assert forward == backward


def test_a_plan_is_immutable():
    p = plan(reg_of({"a": ([], ["a_out"])}), ["a"])
    with pytest.raises(dataclasses.FrozenInstanceError):
        p.order = ()  # type: ignore[misc]
