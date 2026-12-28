"""VER20-21: the gene-state rule of the coverage lens has a public name; the old private name stays for one release."""

import genoarch_variants.coverage as coverage
import pytest


def test_the_rule_has_a_public_name_and_the_private_name_is_the_same_function():
    assert callable(coverage.gene_state)
    assert coverage._gene_state is coverage.gene_state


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
def test_the_public_rule_keeps_its_answers(states, callable_total, unknown_total, expected):
    assert coverage.gene_state(states, callable_total, unknown_total) == expected
