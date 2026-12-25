"""VER22-003: a cohort of exactly `min_families` families is not too small (the abstention is for fewer), and one family fewer is."""

from __future__ import annotations

from genoarch_routing_ext import tool_importers as T

from ._helpers import FIXTURES

PARAMS = {"cohort_families": 40, "min_families": 30, "tested_genes": 18000, "correction": "bonferroni", "alpha": 0.05}


def summarise(families):
    table = (FIXTURES / "tools" / "ramedies.synthetic.tsv").read_text(encoding="utf-8")
    return T.summarise(T.import_table("ramedies", table), {**PARAMS, "cohort_families": families})


def test_exactly_min_families_is_answered_and_one_fewer_abstains():
    at = summarise(30)
    assert at["status"] == "ANSWERED" and at["cohort"]["families_in"] == 30
    below = summarise(29)
    assert below["status"] == "ABSTAINED" and below["abstention"]["reason"] == "cohort_too_small"
    assert summarise(31)["status"] == "ANSWERED"
