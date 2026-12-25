"""The integration shims name exactly the keys that the modules read."""

from __future__ import annotations

from genoarch_routing_ext import S01SimilarityTables, S03Hit, S16KinshipPair, S19ReportedVariants, SL08MatchRecord
from genoarch_routing_ext.match_worksheet import IMPORT_KEYS


def test_the_match_record_shim_holds_the_import_keys():
    assert set(SL08MatchRecord.__annotations__) == set(IMPORT_KEYS)


def test_the_kinship_hit_and_similarity_shims_hold_what_the_modules_read():
    assert set(S16KinshipPair.__annotations__) == {"a", "b", "kinship"}
    assert set(S03Hit.__annotations__) == {"gene_symbol", "kind", "de_novo", "filters_passed"}
    assert set(S01SimilarityTables.__annotations__) == {"ic", "ancestors"}
    assert S19ReportedVariants.__origin__ is dict
