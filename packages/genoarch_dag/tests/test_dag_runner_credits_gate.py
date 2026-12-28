"""Credits (reserve, settle, refund, ceiling) and the governance gate, as seen through the runner."""
import json
import random

import pytest
from dag_helpers import add, make_runner, pin, req
from genoarch_dag import (
    AbstentionReason,
    GateDecision,
    GateRequest,
    Placement,
    RunStatus,
    StageRegistry,
    StageResult,
    StageStatus,
)
from genoarch_dag.gate import GATE_ERROR_CODE, normalise_decision


def credits_registry(costs, used=None):
    """Independent stages s0, s1, ... with the given hold sizes; ``used`` optionally gives the measured use per stage."""
    reg = StageRegistry()
    for i, cost in enumerate(costs):
        measured = None if used is None else used[i]
        add(reg, f"s{i}", lambda ctx, m=measured, i=i: StageResult.ok({f"s{i}_out": 1}, credits_used=m), estimated_credits=cost)
    return reg


# ---- the ceiling -----------------------------------------------------------------------------------------------------------------------------
def test_a_stage_that_would_pass_the_ceiling_is_denied_before_it_runs():
    called = []
    reg = StageRegistry()
    add(reg, "big", lambda ctx: called.append(1) or StageResult.ok({"big_out": 1}), estimated_credits=40)
    rec = make_runner(reg).run(req(["big"], ceiling=30))
    big = rec.stage("big")
    assert big.status is StageStatus.DENIED and big.denial.code == "insufficient_credits" and called == [] and big.attempts == []
    assert "needs 40 credits" in big.denial.detail and "ceiling of 30" in big.denial.detail and big.denial.resolves_with
    assert big.credits_reserved == 0 and rec.ledger["entries"] == [] and rec.status is RunStatus.FAILED


def test_the_ceiling_is_inclusive_and_a_credit_more_is_denied():
    exact = make_runner(credits_registry([10, 20])).run(req(["s0", "s1"], ceiling=30))
    over = make_runner(credits_registry([10, 21])).run(req(["s0", "s1"], ceiling=30))
    assert [s.status.value for s in exact.stage_runs] == ["SUCCEEDED", "SUCCEEDED"] and exact.ledger["spent"] == 30
    assert [s.status.value for s in over.stage_runs] == ["SUCCEEDED", "DENIED"] and over.status is RunStatus.PARTIAL and over.ledger["spent"] == 10


def test_unused_credits_are_released_so_later_stages_can_use_them():
    rec = make_runner(credits_registry([15, 25], used=[5, None])).run(req(["s0", "s1"], ceiling=30))
    assert [s.status.value for s in rec.stage_runs] == ["SUCCEEDED", "SUCCEEDED"] and rec.ledger["spent"] == 30
    assert rec.stage("s0").credits_reserved == 15 and rec.stage("s0").credits_settled == 5


def test_measured_use_above_the_hold_is_clamped_and_the_overrun_is_recorded():
    rec = make_runner(credits_registry([15], used=[20])).run(req(["s0"], ceiling=100))
    assert rec.ledger["spent"] == 15 and rec.stage("s0").attempts[0].credits_overrun == 5 and rec.stage("s0").credits_settled == 15


def test_a_zero_credit_stage_runs_even_under_a_zero_ceiling():
    rec = make_runner(credits_registry([0])).run(req(["s0"], ceiling=0))
    assert rec.stage("s0").status is StageStatus.SUCCEEDED and rec.ledger["spent"] == 0


def test_dependants_of_a_credit_denial_are_blocked_with_the_denial_code():
    reg = credits_registry([50])
    add(reg, "after", requires=["s0_out"])
    rec = make_runner(reg).run(req(["after"], ceiling=10))
    assert rec.stage("after").status is StageStatus.BLOCKED
    assert rec.stage("after").blocked_by == [{"stage": "s0", "status": "DENIED", "class": "insufficient_credits"}]


def test_an_abstention_settles_the_work_actually_done():
    reg = StageRegistry()
    add(reg, "a", lambda ctx: StageResult.abstain("no_evidence_found", detail="synthetic", credits_used=1), estimated_credits=3)
    rec = make_runner(reg).run(req(["a"]))
    assert rec.stage("a").status is StageStatus.ABSTAINED and rec.ledger["spent"] == 1 and rec.stage("a").credits_settled == 1
    assert rec.stage("a").abstention.reason is AbstentionReason.NO_EVIDENCE_FOUND


def test_an_abstention_without_a_measurement_settles_the_whole_hold():
    reg = StageRegistry()
    add(reg, "a", lambda ctx: StageResult.abstain("below_threshold"), estimated_credits=3)
    assert make_runner(reg).run(req(["a"])).ledger["spent"] == 3


@pytest.mark.parametrize("seed", range(25))
def test_random_ceilings_match_a_simple_oracle(seed):
    rng = random.Random(seed)
    costs = [rng.randint(0, 10) for _ in range(rng.randint(1, 6))]
    used = [rng.choice([None, rng.randint(0, cost)]) for cost in costs]
    ceiling = rng.randint(0, 30)
    rec = make_runner(credits_registry(costs, used)).run(req([f"s{i}" for i in range(len(costs))], ceiling=ceiling))
    spent, expected = 0, {}
    for i, cost in enumerate(costs):  # independent stages run in name order
        if cost > ceiling - spent:
            expected[f"s{i}"] = "DENIED"
        else:
            expected[f"s{i}"] = "SUCCEEDED"
            spent += cost if used[i] is None else used[i]
    assert {s.stage: s.status.value for s in rec.stage_runs} == expected and rec.ledger["spent"] == spent <= ceiling and rec.ledger["held"] == 0


# ---- the governance gate ---------------------------------------------------------------------------------------------------------------------
def gate_registry():
    reg = StageRegistry()
    add(reg, "a", resources=["res_a"], placement=Placement.T1_API, estimated_credits=1)
    add(reg, "b", requires=["a_out"], estimated_credits=1)
    return reg


def test_the_gate_sees_identifiers_and_declarations_but_no_case_content():
    seen = []

    def gate(request):
        seen.append(request)
        return GateDecision.allow()

    rec = make_runner(gate_registry(), gate=gate).run(req(["b"], asof="2026-11-30"), pins=[pin("res_a")])
    first = seen[0]
    assert isinstance(first, GateRequest) and (first.stage, first.version, first.governance_id, first.resources, first.knowledge_asof, first.attempt_group) == (
        "a", "1.0.0", "SYN-GOV-T", ("res_a",), "2026-11-30", "g1")
    assert first.placement is Placement.T1_API and first.run_id == rec.run_id and [r.stage for r in seen] == ["a", "b"]
    assert set(vars(first)) == {"run_id", "stage", "version", "governance_id", "placement", "resources", "knowledge_asof", "attempt_group"}


def test_a_gate_denial_becomes_a_denied_stage_with_its_code_and_nothing_is_reserved():
    def gate(request):
        if request.stage == "a":
            return GateDecision.deny("GOV_NO_EGRESS", "ask the data steward for an egress grant", "synthetic reason")
        return GateDecision.allow()

    rec = make_runner(gate_registry(), gate=gate).run(req(["b"]))
    a = rec.stage("a")
    assert a.status is StageStatus.DENIED and (a.denial.code, a.denial.resolves_with, a.denial.detail) == (
        "GOV_NO_EGRESS", "ask the data steward for an egress grant", "synthetic reason")
    assert rec.ledger["entries"] == [] and a.attempts == [] and rec.stage("b").status is StageStatus.BLOCKED
    assert rec.stage("b").blocked_by[0]["class"] == "GOV_NO_EGRESS"


def test_the_gate_is_asked_once_per_stage_not_once_per_try():
    from dag_helpers import scripted
    from genoarch_dag import InfrastructureError

    asked = []
    reg = StageRegistry()
    add(reg, "a", scripted([InfrastructureError(code="x"), InfrastructureError(code="x")], ("a_out",)))
    make_runner(reg, gate=lambda r: asked.append(r.stage) or GateDecision.allow()).run(req(["a"]))
    assert asked == ["a"]


@pytest.mark.parametrize("answer", [True, None, "allow", {"allowed": True}, GateDecision(False), GateDecision(False, "NOT_A_GOV_CODE"),
                                     GateDecision(False, "gov_lower")])
def test_a_malformed_gate_answer_denies_the_stage(answer):
    rec = make_runner(gate_registry(), gate=lambda r: answer).run(req(["a"]))
    assert rec.stage("a").status is StageStatus.DENIED and rec.stage("a").denial.code == "GOV_GATE_ERROR"


def test_a_gate_that_raises_denies_and_its_message_is_not_recorded():
    def gate(request):
        raise RuntimeError("secret detail 987")

    events = []
    rec = make_runner(gate_registry(), gate=gate, sink=lambda kind, **f: events.append((kind, f))).run(req(["a"]))
    assert rec.stage("a").denial.code == "GOV_GATE_ERROR" and "987" not in json.dumps(rec.to_dict()) + json.dumps(events, default=str)


def test_the_gate_is_not_asked_about_stages_that_were_already_decided():
    asked = []

    def gate(request):
        asked.append(request.stage)
        return GateDecision.allow()

    reg = StageRegistry()
    add(reg, "needs_pin", resources=["missing"])
    add(reg, "after", requires=["needs_pin_out"])
    add(reg, "needs_ext", requires=["ext"])
    make_runner(reg, gate=gate).run(req(["after", "needs_ext"], asof="2026-11-30"))
    assert asked == []


def test_a_missing_pin_is_denied_before_the_gate_can_allow_it():
    reg = StageRegistry()
    add(reg, "a", resources=["missing"])
    rec = make_runner(reg, gate=lambda r: GateDecision.deny("GOV_X", "", "")).run(req(["a"], asof="2026-11-30"))
    assert rec.stage("a").denial.code == "ASOF_NO_SNAPSHOT"


def test_the_denial_event_carries_only_the_code():
    events = []
    reg = StageRegistry()
    add(reg, "a")
    make_runner(reg, gate=lambda r: GateDecision.deny("GOV_STOP", "x", "free text detail"), sink=lambda kind, **f: events.append((kind, f))).run(req(["a"]))
    denied = [f for kind, f in events if kind == "stage_denied"]
    assert len(denied) == 1 and denied[0]["detail"] == {"code": "GOV_STOP"}


def test_an_allow_all_gate_never_denies_and_a_deny_all_gate_stops_everything():
    allowed = make_runner(gate_registry()).run(req(["b"]))
    denied = make_runner(gate_registry(), gate=lambda r: GateDecision.deny("GOV_ALL", "", "")).run(req(["b"]))
    assert allowed.status is RunStatus.COMPLETE and denied.status is RunStatus.FAILED
    assert [s.status.value for s in denied.stage_runs] == ["DENIED", "BLOCKED"]


# ---- normalise_decision: what the runner accepts from a gate ----------------------------------------------------------------------------------
def test_normalise_decision_passes_a_well_formed_allow_or_deny_through():
    allow, deny = GateDecision.allow(), GateDecision.deny("GOV_CONSENT_MISSING", "get consent", "no consent on file")
    assert normalise_decision(allow) is allow and normalise_decision(deny) is deny


@pytest.mark.parametrize("raw", [None, True, False, "GOV_X", {"allowed": True}, ("allow",), 1])
def test_normalise_decision_turns_anything_that_is_not_a_decision_into_a_gate_error_denial(raw):
    decision = normalise_decision(raw)
    assert decision.allowed is False and decision.code == GATE_ERROR_CODE == "GOV_GATE_ERROR" and "fix the governance gate" in decision.resolves_with


@pytest.mark.parametrize("code", [None, "", "insufficient_credits", "gov_lower", "GOV_", "GOVX_A", "GOV_" + "A" * 61, "NOT_GOV"])
def test_normalise_decision_refuses_a_denial_without_a_valid_gov_code(code):
    decision = normalise_decision(GateDecision(False, code, "x", "y"))
    assert decision.allowed is False and decision.code == GATE_ERROR_CODE and "without a valid code" in decision.detail
