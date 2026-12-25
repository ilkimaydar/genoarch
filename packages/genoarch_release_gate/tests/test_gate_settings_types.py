"""`GateSettings.min_approvers` is a count of people (VER20-17): a bool is an int in Python, so `True` used to be accepted and meant one approver."""

from __future__ import annotations

import pytest
from genoarch_release_gate import GateSettings


@pytest.mark.parametrize("bad", [True, False, 2.0, 1.5, "2", None, [2]])
def test_min_approvers_must_be_a_whole_number_and_not_a_bool(bad):
    with pytest.raises(ValueError):
        GateSettings(min_approvers=bad)


@pytest.mark.parametrize("good", [1, 2, 5])
def test_whole_numbers_of_one_or_more_are_still_accepted(good):
    assert GateSettings(min_approvers=good).min_approvers == good


def test_the_refusal_does_not_repeat_the_value():
    with pytest.raises(ValueError) as caught:
        GateSettings(min_approvers="CANARY-VALUE-7")
    assert "CANARY" not in str(caught.value)
