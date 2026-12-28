"""SB7-13: the 8g match worksheet fields (similarity percentile against a pinned null, completeness, missing list)."""

from __future__ import annotations

import pytest
from genoarch_routing.common import RoutingError, verify_hash
from genoarch_routing_ext import WorksheetPolicy, best_match_average, make_synthetic_null, worksheet
from genoarch_routing_ext import match_worksheet as W

from ._helpers import eight_g, ontology


def build(null_size=W.NULL_SIZE, **changes):
    data, onto = eight_g(), ontology()
    matches = changes.pop("matches", data["matches"])
    null = make_synthetic_null(sorted(onto["ic"]), size=null_size)
    kw = dict(query_hpo=data["export"]["payload"]["hpo_terms"], ic=onto["ic"], ancestors=onto["ancestors"], null_profiles=null)
    kw.update(changes)
    return worksheet(data["export"], matches, **kw)


def test_the_fold_default_gives_one_record_per_reply_with_the_features():
    out = build()
    assert out["status"] == "ANSWERED" and verify_hash(out) and "rows" not in out and "imports" not in out
    records = {r["match_id"]: r for r in out["records"]}
    assert set(records) == {"m1", "m2", "m3", "m4", "m5"} and records["m5"]["duplicate_of"] == "m2"
    first = records["m1"]["features"]
    assert first["shared_genes"] == ["SYNTHG1"] and first["variant_same"] is True and first["completeness"] == 3
    assert first["hpo_similarity"]["null_size"] == 2000 and first["hpo_similarity"]["null_pinned"] is True and out["null"]["pinned"] is True
    assert records["m3"]["features"]["hpo_similarity"]["score"] is None and records["m3"]["percentile"] is None and records["m3"]["missing"]
    assert all(r["node_score"]["note"].startswith("node-specific") for r in records.values()) and out["outbound_calls"] == 0


def test_a_null_that_is_not_the_pinned_size_is_marked_not_pinned():
    out = build(null_size=200)
    assert out["null"]["pinned"] is False and out["records"][0]["features"]["hpo_similarity"]["null_pinned"] is False


def test_the_model_setting_changes_the_shape_of_the_output():
    fold, two = build(), build(policy=WorksheetPolicy("two_models"))
    assert "records" in fold and "imports" in two and "rows" in two and "records" not in two and fold["output_hash"] != two["output_hash"]
    assert [r["match_id"] for r in two["rows"]] == [r["match_id"] for r in fold["records"]] and two["default_assumed"][0]["choice"] == "two_models"
    assert {i["match_id"] for i in two["imports"]} == {"m1", "m2", "m3", "m4", "m5"}


def test_a_reply_with_contact_data_or_an_extra_field_is_refused():
    for extra in ({"email": "x"}, {"contact_name": "x"}, {"free_text": "x"}):
        data = eight_g()
        data["matches"][0].update(extra)
        with pytest.raises(RoutingError):
            build(matches=data["matches"])


def test_unreadable_replies_are_listed_unranked():
    out = build(unreadable=[{"match_id": "m9", "node": "SYN-NODE-C"}])
    assert out["unreadable"] == [{"match_id": "m9", "node": "SYN-NODE-C", "triage_state": "unreadable"}]


def test_the_similarity_is_symmetric_and_largest_for_identical_profiles():
    onto = ontology()
    a, b = ["HP:9990011", "HP:9990021"], ["HP:9990012", "HP:9990111"]
    assert best_match_average(a, b, onto["ic"], onto["ancestors"]) == pytest.approx(best_match_average(b, a, onto["ic"], onto["ancestors"]))
    assert best_match_average(a, a, onto["ic"], onto["ancestors"]) >= best_match_average(a, b, onto["ic"], onto["ancestors"])
    with pytest.raises(RoutingError):
        best_match_average([], a, onto["ic"], onto["ancestors"])


def test_the_synthetic_null_repeats_from_its_seed_and_has_the_pinned_size():
    terms = sorted(ontology()["ic"])
    assert make_synthetic_null(terms) == make_synthetic_null(terms) and len(make_synthetic_null(terms)) == W.NULL_SIZE
    assert make_synthetic_null(terms, seed=1) != make_synthetic_null(terms, seed=2)
    with pytest.raises(RoutingError):
        make_synthetic_null(terms[:2], length=3)


def test_completeness_counts_phenotype_inheritance_and_variant():
    assert W.completeness({"hpo": ["x"], "inheritance": "de_novo", "variant_same": True, "inheritance_consistent": True}) == 3
    assert W.completeness({"hpo": [], "inheritance": "unknown", "variant_same": "unknown", "inheritance_consistent": "unknown"}) == 0
