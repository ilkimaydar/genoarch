"""SX1-13 / VER15-04 / OD-142: one stage-id spelling, the S01 and S05 adapters, the gate that no spelling can skip."""

import pytest
from genoarch_dag import GateRequest, Placement
from genoarch_entry_ext import budget_adapters as B
from genoarch_runpolicy import DispatchContext, check_alpha, parse_bindings, parse_policy
from genoarch_runpolicy.gate import policy_gate

BINDINGS = parse_bindings(
    {
        "S01": {"kind": "conformal", "field": "alpha", "supported": "any_above_floor"},
        "S05": {"kind": "conformal", "field": "alpha", "supported": "any_above_floor"},
    }
)
CONTEXT = DispatchContext(bindings=BINDINGS, calibration_sets={"S01": {"g": 12}, "S05": {"g": 40}}, strata={"S01": "g", "S05": "g"})
# S05 has no A10 token (UNVERIFIED), so this test names a SYNTHETIC token for it
ALIASES = B.DEFAULT_ALIASES.with_alias("synth_reconcile", "S05")
POLICY = parse_policy({"alpha": "0.05"})


def request(stage):
    return GateRequest("run_synth0001", stage, "1", "gov_synth0001", Placement.T1_API, (), None, "g0")


def test_the_default_table_holds_only_the_one_pair_a_source_states():
    assert B.DEFAULT_ALIASES.pairs == (("phenotype_rank", "S01"),)
    assert B.DEFAULT_ALIASES.token_of("S01") == "phenotype_rank" == B.DEFAULT_ALIASES.token_of("phenotype_rank")
    assert B.DEFAULT_ALIASES.sid_of("phenotype_rank") == "S01" and B.DEFAULT_ALIASES.token_of("S09") is None


def test_the_ver15_04_defect_is_real_on_the_unwrapped_gate_and_fixed_on_the_aliased_one():
    raw = policy_gate(POLICY, CONTEXT)
    assert raw(request("S01")).code == "GOV_POLICY_ALPHA_FLOOR"
    assert raw(request("phenotype_rank")).allowed is True  # the defect: an uncertifiable budget passes under the token spelling
    fixed = B.aliased_gate(POLICY, CONTEXT, ALIASES)
    for name in ("S01", "phenotype_rank"):
        decision = fixed(request(name))
        assert decision.allowed is False and decision.code == "GOV_POLICY_ALPHA_FLOOR"


def test_a_budget_the_group_supports_passes_under_both_spellings():
    wide = parse_policy({"alpha": "0.10"})
    fixed = B.aliased_gate(wide, CONTEXT, ALIASES)
    assert fixed(request("S01")).allowed and fixed(request("phenotype_rank")).allowed


def test_an_unknown_stage_is_refused_when_a_budget_is_set_and_bindings_exist():
    fixed = B.aliased_gate(POLICY, CONTEXT, ALIASES)
    decision = fixed(request("some_other_stage"))
    assert decision.allowed is False and decision.code == "GOV_POLICY_ALPHA_UNAVAILABLE" and decision.resolves_with == "choose_looser_budget"


def test_an_explicit_no_budget_stage_and_the_stage_default_are_not_refused():
    assert B.aliased_gate(POLICY, CONTEXT, ALIASES, no_budget=["some_other_stage"])(request("some_other_stage")).allowed
    assert B.aliased_gate(parse_policy({}), CONTEXT, ALIASES)(request("some_other_stage")).allowed
    assert B.aliased_gate(POLICY, DispatchContext(), ALIASES)(request("some_other_stage")).allowed  # no bindings at all: nothing to certify


def test_rekey_refuses_a_key_without_an_alias_instead_of_dropping_it():
    with pytest.raises(B.StageAliasError):
        B.rekey_context(CONTEXT, B.DEFAULT_ALIASES)  # S05 has no alias here
    keyed = B.rekey_context(CONTEXT, ALIASES)
    assert set(keyed.bindings) == {"phenotype_rank", "synth_reconcile"} and keyed.calibration_sets["phenotype_rank"] == {"g": 12}


def test_the_adapters_give_the_preset_to_s01_and_s05_only():
    wide = parse_policy({"alpha": "0.20"})
    s01 = B.stage_budget(wide, "phenotype_rank", CONTEXT, ALIASES)
    s05 = B.stage_budget(wide, "S05", CONTEXT, ALIASES)
    assert (s01.source, s01.params) == ("policy_preset", {"alpha": "0.20"}) and (s05.source, s05.params) == ("policy_preset", {"alpha": "0.20"})
    other = ALIASES.with_alias("synth_qc", "S02")
    qc = B.stage_budget(wide, "synth_qc", DispatchContext(), other)
    assert qc.source == "not_wired" and qc.alpha_field == "alpha_qc" and qc.params == {"alpha_qc": "0.05"}  # the stage keeps its own default
    assert s01.labels == ("DEFAULT_ASSUMED OD-142(a)",)


def test_the_stage_default_leaves_the_stage_alone_and_a_refusal_carries_the_floor():
    assert B.stage_budget(parse_policy({}), "S01", CONTEXT, ALIASES).params == {}
    refused = B.stage_budget(POLICY, "S01", CONTEXT, ALIASES)
    assert refused.source == "refused" and refused.refused.code == "POLICY_ALPHA_FLOOR" and "0.077" in refused.refused.text


def test_unknown_stage_is_refused_by_the_adapter_too():
    out = B.stage_budget(POLICY, "mystery", CONTEXT, ALIASES)
    assert out.source == "unknown_stage" and out.refused.code == "POLICY_ALPHA_UNAVAILABLE"
    assert B.stage_budget(POLICY, "mystery", CONTEXT, ALIASES, no_budget=["mystery"]).refused is None


def test_option_b_free_alpha_is_passed_through_and_changes_the_output():
    free = parse_policy({"alpha": "0.123"})
    assert B.stage_budget(free, "S01", CONTEXT, ALIASES).refused.code == "POLICY_ALPHA_NOT_PRESET"
    open_ctx = DispatchContext(bindings=BINDINGS, calibration_sets={"S01": {"g": 12}, "S05": {"g": 40}}, strata={"S01": "g", "S05": "g"}, free_alpha=True)
    assert B.stage_budget(free, "S01", open_ctx, ALIASES).refused is None  # 0.123 is above the floor 1/13


def test_the_field_table_matches_the_stage_contracts():
    assert B.ALPHA_FIELDS == {"S01": "alpha", "S02": "alpha_qc", "S05": "alpha", "S06": "alpha6", "S08": "alpha_case", "S13": "alpha13"}
    assert B.PRESET_STAGES == ("S01", "S05")
    assert check_alpha(POLICY, "S01", BINDINGS, {"S01": {"g": 12}}, "g").code == "POLICY_ALPHA_FLOOR"
