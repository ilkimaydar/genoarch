"""R15 pins for the governance gate contract (IMP102): rules that a mutation flip showed the existing suite does not hold.

The gate module states that a denial without a GOV_* code is treated as a denial with the gate error code (fail closed); it does not state the length or
the character class of a code, nor that its two records are immutable, so the tests below pin the current values and say so. Every value here is
SYNTHETIC (invented codes and ids, no real gate, no network).
"""
import dataclasses

import pytest
from genoarch_dag import GateDecision, GateRequest, Placement
from genoarch_dag.gate import GATE_ERROR_CODE, normalise_decision


def denied_with(code):
    """What the runner would see when a gate denies with ``code``."""
    return normalise_decision(GateDecision.deny(code, "synthetic remedy"))


def test_a_gov_code_may_have_60_characters_after_its_prefix_and_not_61():
    """A code is GOV_ followed by 1 to 60 of A-Z, 0-9 and underscore, so GOV_ plus 60 characters is the longest code the runner passes on and one more is
    replaced by the gate error code. Pins the current value; no source states the length. The old suite refused 61 characters and passed one of 59 at
    most (a longest code of 59 stayed green)."""
    longest = "GOV_" + "A" * 60
    assert denied_with(longest).code == longest
    assert denied_with(longest + "A").code == GATE_ERROR_CODE


def test_a_gov_code_of_one_character_after_its_prefix_is_accepted():
    """GOV_X is a valid code: the shortest has one character after the prefix. Pins the current value; no source states it. The old suite used longer
    codes only (requiring two characters stayed green)."""
    assert denied_with("GOV_X").code == "GOV_X"


@pytest.mark.parametrize("code", ["GOV_HOLD_2", "GOV_2", "GOV_9_9"])
def test_a_gov_code_may_carry_digits(code):
    """The character class of a code is A-Z, 0-9 and underscore, so digits are valid. Pins the current value; no source states it. The old suite used
    codes of letters and underscores only (dropping the digits stayed green)."""
    assert denied_with(code).code == code


def test_a_gate_request_and_a_gate_decision_cannot_be_assigned_to():
    """Both records are frozen: a gate that receives a request cannot rewrite it, and a decision cannot be changed after it was made. Pins the current
    value; no source states it. The old suite never assigned to either (making them mutable stayed green)."""
    request = GateRequest("run_a", "stage_a", "1.0.0", "gov_a", Placement.T1_API, ("resource_a",), None, "group_a")
    decision = GateDecision.deny("GOV_X", "synthetic remedy", "synthetic detail")
    with pytest.raises(dataclasses.FrozenInstanceError):
        request.stage = "stage_b"
    with pytest.raises(dataclasses.FrozenInstanceError):
        decision.allowed = True


def test_an_allow_and_a_deny_without_text_carry_no_remedy_and_no_detail():
    """GateDecision.allow() and a denial made with a code alone have an empty resolves_with and an empty detail. Pins the current value; no source
    states it. The old suite never read either field of such a decision."""
    for decision in (GateDecision.allow(), GateDecision.deny("GOV_X"), GateDecision(True)):
        assert (decision.resolves_with, decision.detail) == ("", "")
