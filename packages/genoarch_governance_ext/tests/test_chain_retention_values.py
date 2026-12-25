"""VER19-013: `chain_retention_years` accepts exactly 1, 3 and 7 (D-SF2-2) and nothing else.

The first negative tests used 0, True and 2, so a widened list (for example one that also accepts 9) or a loosened type check went unseen.
"""

from __future__ import annotations

import pytest
from genoarch_governance_ext import DEFAULT_SETTINGS, SettingsError, all_store_classes

ACCEPTED = (1, 3, 7)
REFUSED = (-1, 0, 2, 4, 5, 6, 8, 9, 10, 14, 21, 365, 1.0, 3.0, 7.0, True, False, "3", "7", "", None)


@pytest.mark.parametrize("years", ACCEPTED)
def test_each_accepted_value_builds_and_sets_the_class_c4_days(years):
    settings = DEFAULT_SETTINGS.with_changes(chain_retention_years=years)
    assert settings.chain_retention_years == years
    days = {p.store_class: p.keep_days for p in all_store_classes(settings)}["C4"]
    assert days == years * 365


@pytest.mark.parametrize("years", REFUSED, ids=[repr(v) for v in REFUSED])
def test_every_other_value_is_refused(years):
    with pytest.raises(SettingsError):
        DEFAULT_SETTINGS.with_changes(chain_retention_years=years)


def test_the_accepted_set_is_exactly_the_three_values_of_the_spec():
    ok = []
    for candidate in range(-5, 40):
        try:
            DEFAULT_SETTINGS.with_changes(chain_retention_years=candidate)
        except SettingsError:
            continue
        ok.append(candidate)
    assert ok == list(ACCEPTED)
