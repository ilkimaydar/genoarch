"""The owner choices and the abstention records: fixed messages, DEFAULT_ASSUMED labels, one row per choice."""
import pytest
from genoarch_intake_ext import DEFAULT_ASSUMED, DEFAULT_POLICY, AdapterAbstention, AdapterPolicy
from genoarch_intake_ext.policy import ABSTAIN_MESSAGES, abstain
from pydantic import ValidationError


@pytest.mark.parametrize("code", sorted(ABSTAIN_MESSAGES))
def test_every_abstention_carries_the_fixed_message_of_its_code(code):
    record = abstain(code)
    assert record.message == ABSTAIN_MESSAGES[code] and record.code == code


def test_an_abstention_with_another_message_is_refused_and_the_error_shows_no_input():
    with pytest.raises(ValidationError) as caught:
        AdapterAbstention(code="ADAPT_INTAKE_HELD", message="some other text")
    assert "some other text" not in str(caught.value)


def test_an_unknown_code_is_refused():
    with pytest.raises(ValidationError):
        AdapterAbstention(code="ADAPT_NOT_A_CODE", message="x")


def test_every_default_in_use_is_labelled_default_assumed_with_a_decision_id():
    rows = DEFAULT_POLICY.assumptions()
    assert [r.setting for r in rows] == ["ancestry_from_lab", "other_universe_lists", "s05_new_values", "udpint_status", "validator_placement"]
    assert all(r.label == DEFAULT_ASSUMED and r.decision and r.basis for r in rows)
    assert {r.decision for r in rows} == {"TH17", "TH21", "D-S19-4", "D-S19-5"}


def test_the_first_value_of_each_choice_is_the_default():
    assert DEFAULT_POLICY == AdapterPolicy()
    assert (DEFAULT_POLICY.ancestry_from_lab, DEFAULT_POLICY.other_universe_lists, DEFAULT_POLICY.s05_new_values) == ("REFUSE", "ALL", "PROPOSE")
    assert (DEFAULT_POLICY.udpint_status, DEFAULT_POLICY.validator_placement) == ("PROJECT_OWNED", "CI_ONLY")


def test_the_policy_refuses_an_unknown_value_and_an_extra_field():
    with pytest.raises(ValidationError):
        AdapterPolicy(ancestry_from_lab="GUESS")
    with pytest.raises(ValidationError):
        AdapterPolicy(unknown_setting=True)


def test_a_changed_value_shows_in_the_assumptions():
    rows = AdapterPolicy(ancestry_from_lab="AS_UNKNOWN").assumptions()
    assert next(r for r in rows if r.setting == "ancestry_from_lab").value == "AS_UNKNOWN"
