"""VER22-033 (second part): `summarise` takes `cohort_families` only as a non-negative whole number and a refusal never repeats the bad value."""

from __future__ import annotations

import pytest
from genoarch_routing.common import RoutingError
from genoarch_routing_ext import tool_importers as T

from ._helpers import FIXTURES

PARAMS = {"cohort_families": 40, "min_families": 30, "tested_genes": 18000, "correction": "bonferroni", "alpha": 0.05}


def summarise(families):
    table = (FIXTURES / "tools" / "ramedies.synthetic.tsv").read_text(encoding="utf-8")
    return T.summarise(T.import_table("ramedies", table), {**PARAMS, "cohort_families": families})


@pytest.mark.parametrize("bad", ["not-a-number", "12", 12.5, -1, True, None, [3]])
def test_a_value_that_is_not_a_whole_number_of_families_is_refused_without_repeating_it(bad):
    with pytest.raises(RoutingError) as caught:
        summarise(bad)
    assert str(bad) not in str(caught.value)


def test_zero_families_is_a_whole_number_and_abstains_as_too_small():
    out = summarise(0)
    assert out["status"] == "ABSTAINED" and out["abstention"]["reason"] == "cohort_too_small" and out["cohort"]["families_in"] == 0
