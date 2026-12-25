"""SB7-07: cohort intake for 8e (local single-account cohort; related families flagged)."""

from __future__ import annotations

import pytest
from genoarch_routing import run_cohort
from genoarch_routing.common import RoutingError, verify_hash
from genoarch_routing_ext import CohortPolicy
from genoarch_routing_ext import cohort_intake as K

from ._helpers import SPEC_SB7, load_clean

PAIRS = [{"a": "cr_000001", "b": "cr_000002", "kinship": 0.25}, {"a": "cr_000003", "b": "cr_000004", "kinship": 0.01}]


def spec():
    return load_clean(SPEC_SB7, "8e_input.synthetic.json")


def cases_from(data):
    return [
        {
            "case_ref": "cr_" + format(i, "06d"),
            "family": c["family"],
            "data_linkage": c["data_linkage"],
            "hits": [{"gene_symbol": q["gene_symbol"], "kind": q["kind"], "de_novo": True, "filters_passed": True} for q in c["qualifying"]]
            + [{"gene_symbol": "SYNTHG8", "kind": "missense", "de_novo": False, "filters_passed": True}],
        }
        for i, c in enumerate(data["cases"])
    ]


def run(data=None, pairs=PAIRS, **changes):
    data = data or spec()
    cases = changes.pop("cases", None) or cases_from(data)
    return K.run_intake_and_test(data["cohort_id"], cases, pairs, expected_per_family=data["expected_per_family"], params=data["params"], **changes)


def test_the_intake_reproduces_the_native_8e_result_for_the_same_hits():
    out = run()
    native = run_cohort(spec())
    assert out["status"] == "ANSWERED" and verify_hash(out)
    assert out["genes"] == native["genes"] and out["handoff_8a"] == native["handoff_8a"] == ["SYNTHG1"]
    assert out["intake"]["families_in"] == 36 and out["intake"]["excluded"]["no_linkage"] == 4 and out["intake"]["excluded"]["by_value"]["unknown"] == 1


def test_a_non_de_novo_hit_does_not_qualify():
    hits = [
        {"gene_symbol": "SYNTHG1", "kind": "missense", "de_novo": True, "filters_passed": True},
        {"gene_symbol": "SYNTHG2", "kind": "missense", "de_novo": False, "filters_passed": True},
        {"gene_symbol": "SYNTHG3", "kind": "missense", "de_novo": True, "filters_passed": False},
    ]
    assert K.qualifying_hits(hits) == [{"gene_symbol": "SYNTHG1", "kind": "missense"}]
    with pytest.raises(RoutingError):
        K.qualifying_hits([{"gene_symbol": "", "kind": "missense"}])


def test_related_families_are_flagged_and_the_gene_results_do_not_change():
    flagged, plain = run(), run(pairs=[])
    assert flagged["intake"]["related_pairs"] == [{"a": "cr_000001", "b": "cr_000002", "class": "first_degree"}] and plain["intake"]["related_pairs"] == []
    assert flagged["genes"] == plain["genes"] and flagged["intake"]["related_policy"] == "flag"


def test_a_pair_with_a_family_that_was_left_out_is_not_flagged():
    data = spec()
    cases = cases_from(data)
    cases[1]["data_linkage"] = "no"
    assert run(data, cases=cases)["intake"]["related_pairs"] == []


def test_the_related_classes_setting_changes_what_is_flagged():
    narrow = run(policy=CohortPolicy(related_classes=("duplicate_or_mz",)))
    assert narrow["intake"]["related_pairs"] == [] and narrow["output_hash"] != run()["output_hash"]
    assert run(pairs=[{"a": "cr_000001", "b": "cr_000002", "kinship": 0.1}])["intake"]["related_pairs"][0]["class"] == "second_degree"


def test_hosted_pooling_is_skipped_with_the_reason():
    out = run(policy=CohortPolicy(locality="hosted_pooling"))
    assert (
        out["status"] == "SKIPPED"
        and out["skipped_reason"] == K.SKIP_NOTE
        and out["intake"] is None
        and out["default_assumed"][0]["choice"] == "hosted_pooling"
    )
    assert K.intake("coh_x", [], [], expected_per_family={}, params={}, policy=CohortPolicy("hosted_pooling"))["eight_e_input"] is None


def test_a_small_cohort_abstains_and_the_abstention_comes_from_8e():
    data = spec()
    data["cases"] = data["cases"][:12]
    out = run(data)
    assert (
        out["status"] == "ABSTAINED"
        and out["abstention"]["reason"] == "cohort_too_small"
        and out["intake"]["families_in"] == sum(c["data_linkage"] == "yes" for c in data["cases"])
    )


@pytest.mark.parametrize("refs", [["SYN-E001", "SYN-E002"], ["cr_1", "cr_1"]])
def test_case_references_must_be_opaque_and_unique(refs):
    cases = [{"case_ref": ref, "family": "trio", "data_linkage": "yes", "hits": []} for ref in refs]
    with pytest.raises(RoutingError):
        K.intake("coh_x", cases, [], expected_per_family={}, params={})


def test_a_family_type_or_linkage_value_outside_the_lists_is_refused():
    with pytest.raises(RoutingError):
        K.intake("coh_x", [{"case_ref": "cr_1", "family": "quad", "data_linkage": "yes", "hits": []}], [], expected_per_family={}, params={})
    with pytest.raises(RoutingError):
        K.related_pairs([{"a": "cr_1", "b": "cr_2", "kinship": "high"}], ["cr_1", "cr_2"])


def test_the_sealed_summary_holds_no_case_id_from_the_input():
    text = str(run()["intake"])
    assert "SYN-E" not in text and "SYN-0" not in text
