"""VER23-014: the event verdict gives no score, never a value that cannot be compared, when a gene log-odds value is not a finite number."""

import math

import pytest
from genoarch_svcnv_ext import event_verdict

INF = float("inf")


@pytest.mark.parametrize(
    "llrs",
    [
        {"G": math.nan},
        {"G": 3.0, "H": math.nan},
        {"G": INF},
        {"G": 3.0, "H": -INF},
        {"G": None},
        {"G": "3.0"},
        {"G": True},
    ],
)
def test_a_value_that_is_not_a_finite_number_gives_no_score_and_no_best_gene(llrs):
    out = event_verdict(llrs, 3)
    assert out["score"] is None and out["best_gene"] is None and out["k"] == 3
    assert out["rule"] == "best gene log-odds minus ln(k)" and out["default_assumed"]


def test_finite_values_give_the_same_score_as_before():
    assert event_verdict({"GENE_A": 2.0, "GENE_B": 3.5}, 4)["score"] == round(3.5 - math.log(4), 6)
    assert event_verdict({"GENE_A": -1.5, "GENE_B": 0}, 2)["best_gene"] == "GENE_B"
    assert event_verdict({"GENE_A": 1}, 1)["score"] == 1.0
