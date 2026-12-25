"""VER21-015: S04 shows no headline tier for UNKNOWN, even when the resolver carries one (SB3 section 5, VER12-014); the OK state keeps its headline."""

import genoarch_mito_validity_ext as ext
import pytest

from .test_consumers import _output


def _gene_b_with(state, headline):
    gene = {g.hgnc: g for g in _output().genes}["GENE_B"]
    return gene.model_copy(update={"s04_flag": gene.s04_flag.model_copy(update={"state": state, "headline": headline})})


@pytest.mark.parametrize("state, shown", [("UNKNOWN", None), ("CONFLICT", None), ("OK", "Moderate")])
def test_the_headline_is_dropped_for_unknown_and_conflict_even_when_the_resolver_carries_one(state, shown):
    gene = _gene_b_with(state, "Moderate")
    assert gene.s04_flag.headline == "Moderate" and gene.s04_flag.state == state
    assert ext.flag_display(gene).headline_shown == shown and ext.flag_display(gene).state == state
