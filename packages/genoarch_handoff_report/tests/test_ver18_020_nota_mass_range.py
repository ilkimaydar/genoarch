"""VER18-020: `candidates_for_s07` refuses a none-of-the-above mass that is not a number from 0 to 1.

The mass is a probability. Before this change 5.0 was handed to S07 unchanged. Zero and one are the two ends of the range and are accepted; a flag, a text,
a missing value and a number that is not finite are refused with the fixed text of `HR-NOTA-MASS` (row IF02-006), which never repeats the value.
"""

from __future__ import annotations

import pytest
from genoarch_handoff_report import REFUSALS
from genoarch_handoff_report.codes import HandoffRefusal
from genoarch_handoff_report.s06_s07 import candidates_for_s07


@pytest.mark.parametrize("mass", [0, 0.0, 0.05, 0.1, 0.5, 1, 1.0])
def test_a_mass_from_zero_to_one_is_passed_on_unchanged(mass):
    plan = candidates_for_s07([], mass)
    assert plan.nota_prior == mass and type(plan.nota_prior) is type(mass)


@pytest.mark.parametrize(
    "mass",
    [5.0, -0.1, 1.0000001, 2, -1, float("nan"), float("inf"), float("-inf"), True, False, "0.1", None, [0.1]],
    ids=lambda value: type(value).__name__ + str(value)[:12],
)
def test_a_mass_outside_zero_to_one_or_not_a_number_is_refused_with_fixed_text(mass):
    with pytest.raises(HandoffRefusal) as caught:
        candidates_for_s07([], mass)
    refusal = caught.value
    assert refusal.code == "HR-NOTA-MASS" and refusal.rows == ("IF02-006",)
    assert str(refusal) == f"HR-NOTA-MASS: {REFUSALS['HR-NOTA-MASS'][0]}" and str(mass) not in refusal.message
