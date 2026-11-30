"""Characterisation tests for degenerate inputs (no behaviour change)."""
import pytest
from genoarch_core.engine import QueryError


def test_empty_and_unknown_present_terms_raise(mini_engine):
    for present in ([], ["HP:9999999"], ["nonsense"], ["HP:0000006"]):
        with pytest.raises(QueryError, match="At least one valid present"):
            mini_engine.analyze(present, null_samples=0)


def test_only_absent_terms_raise(mini_engine):
    with pytest.raises(QueryError):
        mini_engine.analyze([], ["HP:0001166"], null_samples=0)


def test_duplicate_and_alias_formats_collapse_to_one_term(mini_engine):
    base = mini_engine.analyze(["HP:0001166"], null_samples=0)
    dup = mini_engine.analyze(["HP:0001166"] * 5 + [" HP:0001166 "], null_samples=0)
    assert base["diseases"] == dup["diseases"]
    assert [t["id"] for t in dup["query"]["present_used"]] == ["HP:0001166"]


def test_unknown_absent_term_is_reported_not_fatal(mini_engine):
    r = mini_engine.analyze(["HP:0001166"], ["HP:9999999"], null_samples=0)
    assert r["query"]["unresolved"] and r["query"]["unresolved"][0]["role"] == "absent"


def test_open_world_test_is_skipped_below_twenty_samples(mini_engine):
    """Documents current behaviour: 1..19 samples silently skip the test and report abstain False."""
    for n in (0, 1, 19):
        ow = mini_engine.analyze(["HP:0001166"], null_samples=n)["uncertainty"]["open_world"]
        assert ow["p_value"] is None and ow["abstain"] is False and ow["samples"] == n
    assert mini_engine.analyze(["HP:0001166"], null_samples=20)["uncertainty"]["open_world"]["p_value"] is not None


def test_large_query_with_all_known_terms_runs(mini_engine):
    kb = mini_engine.kb
    ids = [kb.term_ids[i] for i in range(kb.n_terms)] * 3
    r = mini_engine.analyze(ids, null_samples=0)
    assert r["diseases"] and r["uncertainty"]["top1_posterior"] > 0
