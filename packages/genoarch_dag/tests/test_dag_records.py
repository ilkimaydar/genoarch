"""Payload dataclasses: results, abstentions, the status machine, requests and records."""
import itertools

import pytest
from genoarch_dag import (
    ALLOWED_TRANSITIONS,
    TERMINAL_STATUSES,
    Abstention,
    AbstentionReason,
    AsofMode,
    Denial,
    DeterminismClass,
    Failure,
    FailureClass,
    IllegalTransition,
    ResourcePin,
    RunRequest,
    Skip,
    SkipCode,
    StageResult,
    StageRun,
    StageStatus,
)

ALL = list(StageStatus)


def test_a_stage_result_holds_outputs_or_an_abstention_never_both_or_neither():
    assert StageResult.ok({"x": 1}).outputs == {"x": 1}
    assert StageResult.abstain("no_evidence_found").abstention.reason is AbstentionReason.NO_EVIDENCE_FOUND
    with pytest.raises(ValueError):
        StageResult()
    with pytest.raises(ValueError):
        StageResult(outputs={"x": 1}, abstention=Abstention(AbstentionReason.BELOW_THRESHOLD))


@pytest.mark.parametrize("bad", [-1, True, 1.5, "2"])
def test_credits_used_is_a_non_negative_integer(bad):
    with pytest.raises(ValueError):
        StageResult.ok({"x": 1}, credits_used=bad)


@pytest.mark.parametrize("code", ["insufficient_credits", "licence_forbids", "GOV_EGRESS_CEILING", "anything"])
def test_denial_codes_are_not_abstention_reasons(code):
    with pytest.raises(ValueError):
        StageResult.abstain(code)


def test_the_abstention_reasons_are_a10s_minus_the_two_that_became_denials():
    assert {r.value for r in AbstentionReason} == {"below_threshold", "no_evidence_found", "ambiguous_mapping", "input_out_of_domain",
                                                   "upstream_abstained", "sequence_too_long"}


def test_payload_to_dict_forms():
    ab = Abstention(AbstentionReason.UPSTREAM_ABSTAINED, "d", "n", "a", AbstentionReason.BELOW_THRESHOLD, ("a", "b"))
    assert ab.to_dict() == {"reason": "upstream_abstained", "detail": "d", "next_action": "n", "origin_stage": "a", "origin_reason": "below_threshold",
                            "via": ["a", "b"]}
    assert Denial("insufficient_credits", "fund it", "d").to_dict() == {"code": "insufficient_credits", "detail": "d", "resolves_with": "fund it"}
    failure = Failure(FailureClass.TIMEOUT, False, "stage_timeout", 2)
    assert failure.to_dict() == {"class": "timeout", "retryable": False, "code": "stage_timeout", "attempts": 2}
    assert Skip(SkipCode.CANCELLED, "r", "x").to_dict() == {"code": "cancelled", "reason": "r", "origin_stage": "x"}


def fresh():
    return StageRun(stage="s", version="1", determinism_class=DeterminismClass.EXACT)


@pytest.mark.parametrize("old,new", list(itertools.product(ALL, ALL)))
def test_every_status_pair_follows_the_transition_table(old, new):
    run = fresh()
    run.status = old
    if new in ALLOWED_TRANSITIONS[old]:
        run.transition(new, "2026-12-23T10:00:00.000Z")
        assert run.status is new and run.history[-1] == {"status": new.value, "at": "2026-12-23T10:00:00.000Z"}
    else:
        with pytest.raises(IllegalTransition):
            run.transition(new, "2026-12-23T10:00:00.000Z")
        assert run.status is old and run.history == []


def test_terminal_statuses_have_no_exit_and_the_others_do():
    for status in ALL:
        assert (status in TERMINAL_STATUSES) == (not ALLOWED_TRANSITIONS[status])
    assert StageStatus.CANCELLING not in TERMINAL_STATUSES and StageStatus.CANCELLED in TERMINAL_STATUSES


def test_the_nine_a10_statuses_plus_two_cancel_statuses_are_all_present():
    assert [s.value for s in ALL] == ["PENDING", "READY", "RUNNING", "SUCCEEDED", "ABSTAINED", "SKIPPED", "FAILED", "BLOCKED", "DENIED", "CANCELLING",
                                      "CANCELLED"]


def test_stage_run_to_dict_omits_absent_optional_blocks_and_includes_set_ones():
    run = fresh()
    assert not {"abstention", "denial", "failure", "skip", "blocked_by", "tolerance", "replay_source"} & set(run.to_dict())
    run.denial = Denial("GOV_X")
    run.blocked_by = [{"stage": "a", "status": "FAILED", "class": "timeout"}]
    out = run.to_dict()
    assert out["denial"]["code"] == "GOV_X" and out["blocked_by"][0]["stage"] == "a" and out["credits"] == {"reserved": 0, "settled": 0}


def request(**kw):
    base = {"case_ref": "SYN-1", "governance_id": "SYN-G", "stages": ("a",), "ceiling_credits": 5}
    base.update(kw)
    return RunRequest(**base)


def test_run_request_serialises_with_the_case_digests_it_is_given():
    out = request(knowledge_asof="2026-11-30", profile_params={"a": {"n": 1}}).to_dict({"case_in": "d" * 64})
    assert out["stages"] == ["a"] and out["profile"]["params"] == {"a": {"n": 1}} and out["case_input_hashes"] == {"case_in": "d" * 64}


@pytest.mark.parametrize("kw", [
    {"case_ref": "a" + "@" + "example.invalid"}, {"case_ref": ""}, {"governance_id": "has space"}, {"profile_name": "x/y"}, {"stages": ()}, {"stages": (1,)},
    {"ceiling_credits": -1}, {"ceiling_credits": True}, {"ceiling_credits": 1.5}, {"root_seed": True}, {"root_seed": "7"},
    {"knowledge_asof": "2026-13-45"}, {"knowledge_asof": "2026-1-5"}, {"knowledge_asof": "20261130"}, {"knowledge_asof": 5},
    {"knowledge_asof": "\u0662\u0660\u0662\u0666-\u0661\u0661-\u0663\u0660"}, {"knowledge_asof": "2026-11-30\n"},
])
def test_run_request_refuses_bad_fields(kw):
    with pytest.raises(ValueError):
        request(**kw)


def test_resource_pin_round_trips_and_counts_modes():
    pin = ResourcePin("r", "release_tag", AsofMode.APPROXIMATE, True, "p1", "https://example.invalid/r", "2026-12-23", "a" * 64, "B")
    assert ResourcePin.from_dict(pin.to_dict()) == pin
    assert pin.to_dict()["asof_mode"] == "approximate"
