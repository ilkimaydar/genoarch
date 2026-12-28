"""R15 pin (IMP103) for the retention-class order of the amendment rule of genoarch_gov. Every record here is SYNTHETIC (no real person, protocol or approval).

The README (Owner decisions, D-SF1-2) names the retention classes R0 to R3 with tier caps, and says that a widening needs a fresh amendment_widen attestation.
The order of the four names follows their numbers; no source states the ranks otherwise, so the test pins the current order.
"""
import copy

import genoarch_gov as gov
import pytest

from ._helpers import load_example

CLASSES = ("R0", "R1", "R2", "R3")


@pytest.mark.parametrize("old_class", CLASSES)
@pytest.mark.parametrize("new_class", CLASSES)
def test_a_higher_retention_class_is_a_widening_and_the_same_or_a_lower_one_is_not(old_class, new_class):
    """RETENTION_LEVELS (PIN15-gov-001): R0 < R1 < R2 < R3, all sixteen ordered pairs, with the purge days left as they are."""
    old = copy.deepcopy(load_example("cgr_c1_deidentified"))
    new = copy.deepcopy(old)
    old["retention"]["class"] = old_class
    new["retention"]["class"] = new_class
    expected = ["retention"] if CLASSES.index(new_class) > CLASSES.index(old_class) else []
    assert gov.widened(old, new) == expected
