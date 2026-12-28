"""F6a: the dispatch checks that run before any stage starts (SX1 checks F6A-3.xx, SX1-14)."""
import dataclasses
from datetime import date

import pytest
from genoarch_resources import Register
from genoarch_runpolicy import (
    DispatchContext,
    RunPolicy,
    check_request,
    class_letters,
    dispatch,
    excluded_resource_ids,
    excluded_stages,
    parse_bindings,
    register_holdings,
    release_dates,
    resolve_asof,
    stamp_request,
)

from .helpers import REGISTER_FILE, load_example

POL = load_example("run_policies.synthetic.json")
P = {name: RunPolicy.model_validate(raw) for name, raw in POL["policies"].items()}
STAGES = ["S01", "S05", "S09"]
CTX = DispatchContext(
    holdings=POL["held_snapshots"],
    bindings=parse_bindings(POL["bindings"]),
    calibration_sets=POL["calibration_sets"],
    strata={"S01": "text|n4-6|mid", "S05": "all"},
    stage_needs=POL["stage_needs"],
)


def request_for(policy):
    return {"profile_hash": policy.policy_hash, "knowledge_asof": policy.knowledge_asof}


def test_a_valid_policy_dispatches_every_stage():
    result = dispatch(P["P1"], request_for(P["P1"]), STAGES, CTX)
    assert result.refusal is None and result.started == tuple(STAGES)  # F6A-3.01
    assert result.budget_not_applicable == ("S09",) and result.carry_forward is True
    assert result.excluded_stages == {"S11": ("RES_X",)}


def test_a_required_resource_without_a_snapshot_refuses_before_any_stage_and_names_the_earliest_date():
    result = dispatch(P["P_no_snapshot"], request_for(P["P_no_snapshot"]), STAGES, CTX)
    refusal = result.refusal
    assert refusal.code == "ASOF_NO_SNAPSHOT" and result.started == ()  # F6A-3.02
    assert "2025-09-01" in refusal.text and "nothing was substituted" in refusal.text and "on or before" in refusal.text
    assert refusal.resolves_with == ("choose_later_asof", "supply_archived_copy")


def test_a_resource_with_no_dated_history_gets_the_second_wording():
    refusal = dispatch(P["P_no_history"], request_for(P["P_no_history"]), STAGES, CTX).refusal
    assert refusal.code == "ASOF_NO_SNAPSHOT" and "keeps no dated history" in refusal.text  # F6A-3.03


def test_a_request_whose_date_differs_from_the_policy_is_refused_and_nothing_starts():
    result = dispatch(P["P1"], {"profile_hash": P["P1"].policy_hash, "knowledge_asof": "2023-01-01"}, STAGES, CTX)
    assert result.refusal.code == "POLICY_ASOF_MISMATCH" and result.started == ()  # F6A-3.04
    wrong_date = {"profile_hash": P["P3"].policy_hash, "knowledge_asof": "2023-01-01"}
    assert dispatch(P["P3"], wrong_date, STAGES, CTX).refusal.code == "POLICY_ASOF_MISMATCH"  # F6A-3.05
    assert dispatch(P["P1"], {"profile_hash": P["P1"].policy_hash}, STAGES, CTX).refusal.code == "POLICY_ASOF_MISMATCH"  # the date is missing


def test_a_request_that_names_another_policy_is_refused():
    result = dispatch(P["P1"], {"profile_hash": P["P2"].policy_hash, "knowledge_asof": "2024-06-01"}, STAGES, CTX)
    assert result.refusal.code == "POLICY_HASH_MISMATCH" and result.started == ()
    assert check_request(P["P1"], {"knowledge_asof": "2024-06-01"}) is None  # a request that carries no hash is judged on its date only


def test_one_unsupported_stage_refuses_the_whole_run():
    result = dispatch(P["P2"], request_for(P["P2"]), STAGES, CTX)
    assert result.refusal.code == "POLICY_ALPHA_UNAVAILABLE" and result.started == () and result.refusal.stage == "S05"  # F6A-3.06


def test_the_first_refusal_wins_and_as_of_comes_before_budget():
    both = RunPolicy.model_validate(
        {"alpha": "0.05", "asof": {"knowledge_asof": "2024-06-01", "resources": [{"resource_id": "GENCC", "required": True}]}}
    )
    assert dispatch(both, request_for(both), STAGES, CTX).refusal.code == "ASOF_NO_SNAPSHOT"


def test_an_optional_approximate_resource_without_a_snapshot_does_not_refuse():
    assert resolve_asof(P["P1"], POL["held_snapshots"]) is None  # F6A-3.07


def test_resource_order_does_not_change_the_refusal():
    resources = [{"resource_id": rid, "required": True} for rid in ("ZZZ", "AAA")]
    forward = RunPolicy.model_validate({"asof": {"knowledge_asof": "2024-06-01", "resources": resources}})
    backward = RunPolicy.model_validate({"asof": {"knowledge_asof": "2024-06-01", "resources": resources[::-1]}})
    assert resolve_asof(forward, {}).text == resolve_asof(backward, {}).text and "AAA" in resolve_asof(forward, {}).text


def test_the_strictly_before_rule_refuses_a_release_dated_on_the_day():
    raw = {"asof": {"knowledge_asof": "2024-01-01", "rule": "strictly_before", "resources": [{"resource_id": "HPO", "required": True}]}}
    refusal = resolve_asof(RunPolicy.model_validate(raw), POL["held_snapshots"])
    assert refusal.code == "ASOF_NO_SNAPSHOT" and "dated before that day" in refusal.text
    raw["asof"]["rule"] = "on_or_before"
    assert resolve_asof(RunPolicy.model_validate(raw), POL["held_snapshots"]) is None


def test_release_dates_accepts_dates_strings_rows_and_undated_rows():
    register = Register.from_files([REGISTER_FILE])
    rows = register.releases("syn-freq")
    assert release_dates(["2024-01-01", date(2025, 3, 1)]) == [date(2024, 1, 1), date(2025, 3, 1)]
    assert release_dates(rows) == [date(2024, 1, 15), date(2025, 3, 1), date(2026, 6, 30)]


def test_holdings_can_come_from_a_genoarch_resources_register():
    register = Register.from_files([REGISTER_FILE])
    holdings = register_holdings(register, {"FREQ": "syn-freq"})
    early = RunPolicy.model_validate({"asof": {"knowledge_asof": "2024-06-01", "resources": [{"resource_id": "FREQ", "required": True}]}})
    too_early = RunPolicy.model_validate({"asof": {"knowledge_asof": "2023-06-01", "resources": [{"resource_id": "FREQ", "required": True}]}})
    assert resolve_asof(early, holdings) is None
    refused = resolve_asof(too_early, holdings)
    assert refused.code == "ASOF_NO_SNAPSHOT" and "2024-01-15" in refused.text


def test_licence_class_exclusions_name_the_stages_that_lose_a_resource():
    register = Register.from_files([REGISTER_FILE])
    letters = class_letters(register, ["SYN-001", "SYN-004", "SYN-005", "SYN-099"])
    assert letters == {"SYN-001": "A", "SYN-004": "B", "SYN-005": "C", "SYN-099": "U"}
    policy = RunPolicy.model_validate({"exclude": {"licence_classes": ["C", "U"], "resource_ids": ["SYN-001"]}})
    assert excluded_resource_ids(policy, letters) == ("SYN-001", "SYN-005", "SYN-099")
    needs = {"S01": ["SYN-001", "SYN-004"], "S05": ["SYN-004"], "S11": ["SYN-005"]}
    assert excluded_stages(policy, needs, letters) == {"S01": ("SYN-001",), "S11": ("SYN-005",)}
    assert excluded_stages(P["P3"], POL["stage_needs"]) == {}  # F6A-4.04, second half


def test_a_dispatch_result_is_immutable():
    result = dispatch(P["P1"], request_for(P["P1"]), STAGES, CTX)
    with pytest.raises(dataclasses.FrozenInstanceError):
        result.started = ()


def test_a_stamped_schema_request_passes_the_dispatch_check():
    request = stamp_request(P["P1"], governance_id="gov_synth00001", stages=["variant_consequence", "phenotype_rank"], ceiling_credits=100)
    assert request.profile_hash == P["P1"].policy_hash and request.knowledge_asof == "2024-06-01"
    assert dispatch(P["P1"], request, STAGES, CTX).refusal is None
    assert dispatch(P["P2"], request, STAGES, CTX).refusal.code == "POLICY_HASH_MISMATCH"
