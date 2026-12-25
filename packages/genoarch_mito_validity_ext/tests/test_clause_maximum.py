"""VER21-007: a combining clause with a maximum holds only up to that count, and a minimum holds from that count. SYNTHETIC data only.

Before this file no test gave a clause a maximum, so the maximum test could be removed from the matcher with every test still green.
"""

import genoarch_mito_validity_ext as ext
import pytest


def _table(clause):
    row = ext.CombiningRow(tier="up", side="pathogenic", all_of=(clause,))
    return ext.CombiningTable(ruleset="toy", source="SYNTHETIC", status="SYNTHETIC", uncertain_tier="uncertain", rows=(row,))


def _request(n):
    items = tuple(ext.CountedItem(code="PP3", direction="pathogenic", strength="supporting", status="person_entered") for _ in range(n))
    return ext.VariantRequest(id="MT-1-A-C", locus=None, predictor_listed=None, counted=items, uncounted=(), entry_forms=())


@pytest.mark.parametrize("n, holds", [(1, True), (2, True), (3, False), (4, False)])
def test_a_clause_maximum_is_honoured(n, holds):
    clause = ext.Clause(direction="pathogenic", strength="supporting", minimum=1, maximum=2)
    result = ext.classify_chrm(_request(n), _table(clause))
    assert result.counts == {"pathogenic:supporting": n}
    assert (result.tier, result.matched) == (("up", ("up",)) if holds else ("uncertain", ()))


@pytest.mark.parametrize("n, holds", [(1, False), (2, True), (3, True)])
def test_a_clause_without_a_maximum_has_no_upper_limit_and_the_minimum_counts_from_itself(n, holds):
    clause = ext.Clause(direction="pathogenic", strength="supporting", minimum=2)
    result = ext.classify_chrm(_request(n), _table(clause))
    assert (result.tier, result.matched) == (("up", ("up",)) if holds else ("uncertain", ()))
