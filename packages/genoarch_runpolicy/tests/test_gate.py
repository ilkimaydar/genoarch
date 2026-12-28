"""The policy as a genoarch_dag governance gate, and the genoarch_prov sensitive-value backstop in the export check."""
import json

from genoarch_dag import GateRequest, Placement
from genoarch_dag.gate import normalise_decision
from genoarch_runpolicy import DispatchContext, RunPolicy, check_export, parse_bindings, release_dates
from genoarch_runpolicy.gate import policy_gate

from .helpers import load_example

POL = load_example("run_policies.synthetic.json")
P = {name: RunPolicy.model_validate(raw) for name, raw in POL["policies"].items()}
CTX = DispatchContext(
    holdings={k: release_dates(v) for k, v in POL["held_snapshots"].items()},
    bindings=parse_bindings(POL["bindings"]),
    calibration_sets=POL["calibration_sets"],
    strata={"S01": "text|n1-3|low", "S05": "all"},
)


def _request(stage="S09", asof="2025-10-01", resources=()):
    return GateRequest(run_id="run_synth_0001", stage=stage, version="1", governance_id="gov_synth00001", placement=Placement.T1_API,
                       resources=tuple(resources), knowledge_asof=asof, attempt_group="g1")


def test_a_stage_that_meets_the_policy_is_allowed():
    gate = policy_gate(P["P_default"], CTX)
    assert gate(_request(asof=None)).allowed


def test_a_request_with_another_as_of_date_is_denied_with_a_gov_code_the_dag_accepts():
    policy = P["P1"]
    gate = policy_gate(policy, CTX)
    wrong = gate(_request(asof="2000-01-01"))
    assert not wrong.allowed and wrong.code == "GOV_POLICY_ASOF_MISMATCH"
    assert normalise_decision(wrong) is wrong  # a well-formed denial: the dag does not turn it into GOV_GATE_ERROR


def test_a_required_resource_with_no_held_release_is_denied_and_nothing_is_substituted():
    gate = policy_gate(P["P_no_snapshot"], CTX)
    decision = gate(_request(asof=P["P_no_snapshot"].knowledge_asof))
    assert not decision.allowed and decision.code == "GOV_ASOF_NO_SNAPSHOT" and "nothing was substituted" in decision.detail
    assert decision.resolves_with == "choose_later_asof,supply_archived_copy"


def test_the_budget_is_checked_per_stage_and_a_stage_without_a_binding_is_not_applicable_not_denied():
    policy = RunPolicy.model_validate({"alpha": "0.05"})
    gate = policy_gate(policy, CTX)
    low = gate(_request(stage="S01", asof=None))
    assert not low.allowed and low.code == "GOV_POLICY_ALPHA_FLOOR" and "0.077" in low.detail
    assert gate(_request(stage="S09", asof=None)).allowed


def test_an_exclusion_never_denies_a_stage():
    gate = policy_gate(P["P1"], CTX)
    assert gate(_request(stage="S11", asof=P["P1"].knowledge_asof, resources=("RES_X",))).allowed


def test_the_provenance_backstop_finds_an_address_shaped_value_without_naming_it():
    export = json.loads(json.dumps(load_example("f6d_local_profile.synthetic.json")["export_level1"]))
    assert not [f for f in check_export(export) if f.kind == "VALUE_SENSITIVE"]
    address = "person" + "@" + "example.invalid"
    export["loss_manifest"][3]["replaced_by"] = address
    found = [f for f in check_export(export) if f.kind == "VALUE_SENSITIVE"]
    assert len(found) == 1 and address not in repr(found)
