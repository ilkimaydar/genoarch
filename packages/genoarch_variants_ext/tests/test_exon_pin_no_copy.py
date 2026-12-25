"""VER20-21: the gene-state rule of the exon pin is the sibling package's function, not a copy of it (P13: compose by import)."""

import genoarch_variants.coverage as sibling
import genoarch_variants_ext.exon_pin as pin
import pytest


def test_the_gene_state_rule_is_the_sibling_function_and_not_a_copy_of_it():
    # Before the fix exon_pin held its own copy of this function, line for line.
    assert pin._gene_state is sibling._gene_state


@pytest.mark.parametrize(
    "states,callable_total,unknown_total,expected",
    [
        (["FULL", "FULL"], 10, 0, "assessed_adequately"),
        (["NONE", "NONE"], 0, 0, "not_assessed"),
        (["NONE", "UNKNOWN"], 0, 5, "coverage_unknown"),
        (["FULL", "PARTIAL"], 7, 0, "assessed_with_gaps"),
        ([], 0, 0, "assessed_with_gaps"),
    ],
)
def test_the_gene_state_rule_keeps_its_four_answers(states, callable_total, unknown_total, expected):
    assert pin._gene_state(states, callable_total, unknown_total) == expected
