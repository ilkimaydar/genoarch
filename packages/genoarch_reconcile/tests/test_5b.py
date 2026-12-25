"""5b next-best-test selection: gains, noise floor, flags, ledger, ordering, abstention, adapters."""
import numpy as np
import pytest
from _util import example, spec_output
from genoarch_phenotyping import NextPhenotype
from genoarch_reconcile import S04Variant, S5bInput, eig_bayes, eig_s05, noise_floor, rank_candidates, second_allele_candidates, softmax
from genoarch_reconcile._base import dump
from genoarch_reconcile.adapters import candidates_from_s01_next, candidates_from_s04
from genoarch_reconcile.models_sb5 import S5bInput as S5bModel
from genoarch_reconcile.nextbest import table_problem


def inp(**changes):
    return S5bInput(**{**example("5b.input.json"), **changes})


def cand(id_, p, n_eff=20, kind="extra_hpo_terms", cost="C1", **extra):
    return {"id": id_, "kind": kind, "source": "TEST", "cost_class": cost, "target_ranks": [1], "detail": "d",
            "likelihood": {"outcomes": ["a", "b"], "p": p, "n_eff": n_eff}, **extra}


def test_spec_example_reproduces_including_noise_floors():
    got = dump(rank_candidates(inp()))
    for key in ("unranked", "flags"):
        assert got.pop(key) in ([], )
    for r in got["rule_items"]:
        assert r.pop("flags") == []
    assert got == spec_output("example_5b.output.json")


def test_softmax_reproduces_the_s05_example_posteriors():
    assert [round(x, 3) for x in softmax([0.3, -0.3, 0.0], 2.0)] == [0.384, 0.285, 0.331]
    # The spec prints NOTA 0.061 for its answered example; the softmax of its own scores is 0.0615 (0.062 rounded), so it was set to make the three sum to 1.
    assert softmax([1.9 + 3.4, 0.6 - 0.4, 0.0], 2.0) == pytest.approx([0.871, 0.068, 0.061], abs=1e-3)


def test_the_two_gains_are_equal_at_temperature_one_over_random_tables():
    rng = np.random.default_rng(7)
    for _ in range(200):
        table = rng.dirichlet(np.ones(3), size=3).T  # columns sum to 1
        scores = rng.normal(size=3)
        assert eig_s05(scores, 1.0, table) == pytest.approx(eig_bayes(scores, 1.0, table), abs=1e-9)


def test_bayes_gain_is_non_negative_and_bounded_and_equal_columns_give_zero():
    rng = np.random.default_rng(11)
    for _ in range(100):
        table = rng.dirichlet(np.ones(2), size=4).T
        scores = rng.normal(size=4)
        g = eig_bayes(scores, 2.0, table)
        assert -1e-12 <= g <= np.log2(4) + 1e-9
    same = np.array([[0.3, 0.3, 0.3], [0.7, 0.7, 0.7]])
    assert eig_s05([0.3, -0.3, 0.0], 2.0, same) == pytest.approx(0.0, abs=1e-12)


def test_noise_floor_is_positive_deterministic_and_falls_with_n_eff():
    table = np.array(example("5b.input.json")["candidates"][0]["likelihood"]["p"])
    floors = [noise_floor([0.3, -0.3, 0.0], 2.0, table, n, 400, 0.95, 5) for n in (5, 20, 80)]
    assert all(f > 0 for f in floors) and floors[0] > floors[1] > floors[2]
    assert floors[1] == noise_floor([0.3, -0.3, 0.0], 2.0, table, 20, 400, 0.95, 5)


def test_a_candidate_below_noise_is_listed_below_and_not_ranked():
    out = rank_candidates(inp())
    assert [i.id for i in out.ranked] == ["C-A", "C-E"] and [i.id for i in out.below_noise] == ["C-B"]
    assert out.below_noise[0].above_noise is False


def test_abstains_when_nothing_beats_noise_and_a_rule_item_prevents_it():
    flat = cand("X", [[0.3, 0.3, 0.3], [0.7, 0.7, 0.7]], n_eff=9)
    out = rank_candidates(S5bModel(**{**example("5b.input.json"), "candidates": [flat]}))
    assert out.abstained and out.code == "NO_ITEM_ABOVE_NOISE" and out.resolves_with == [{"action": "reanalysis_later", "source": "S08"}]
    assert out.message.startswith("No candidate evidence is expected to change the ranking by more than noise. The best candidate, X,")
    assert out.message.endswith("Research planning only, not a test order.")
    rule = {"id": "R", "kind": "reanalysis_later", "source": "S08", "cost_class": "C0", "target_ranks": [], "detail": "d"}
    kept = rank_candidates(S5bModel(**{**example("5b.input.json"), "candidates": [flat, rule]}))
    assert not kept.abstained and [r.id for r in kept.rule_items] == ["R"]


def test_empty_candidate_list_abstains_without_inventing_a_best_candidate():
    out = rank_candidates(S5bModel(**{**example("5b.input.json"), "candidates": []}))
    assert out.abstained and "No candidate evidence was available" in out.message


def test_ledger_removes_done_tests_and_a_missing_ledger_lists_sequencing_kinds_unranked():
    out = rank_candidates(inp())
    assert [r.id for r in out.removed] == ["C-F"]
    out = rank_candidates(inp(ledger=None))
    assert out.flags == ["LEDGER_MISSING"] and out.removed == []
    assert {r.id for r in out.unranked} == {"C-C", "C-D", "C-F"} and all("LEDGER_MISSING" in r.flags for r in out.unranked)
    assert [i.id for i in out.ranked] == ["C-A", "C-E"]


def test_producer_numbers_pass_through_with_their_unit_and_get_no_gain():
    item = next(r for r in rank_candidates(inp()).rule_items if r.id == "C-C")
    assert item.gain is None and item.source_value == {"name": "gain_per_cost", "value": 0.22, "unit": "S04 units, not bits"}


def test_a_malformed_table_becomes_a_rule_item_that_names_the_producer():
    bad = cand("BAD", [[0.5, 0.5, 0.5], [0.4, 0.4, 0.4]])
    bad["source"] = "S99"
    out = rank_candidates(S5bModel(**{**example("5b.input.json"), "candidates": [bad]}))
    (item,) = out.rule_items
    assert item.flags == ["TABLE_REJECTED"] and "S99" in item.detail and "sum to 1" in item.detail
    assert table_problem([[1.0, 1.0]], 3, 2) and table_problem([[0.5, 0.5, 0.5]], 3, 1) and table_problem([[float("nan"), 1.0, 1.0], [0.0, 0.0, 0.0]], 3, 2)


def test_temperature_flag_is_set_at_two_and_absent_at_one_and_floor_flag_works():
    assert "TEMPERATURE_SENSITIVE" in rank_candidates(inp()).ranked[0].flags
    one = inp(s05={**example("5b.input.json")["s05"], "temperature": 1.0})
    assert all("TEMPERATURE_SENSITIVE" not in i.flags for i in rank_candidates(one).ranked + rank_candidates(one).below_noise)
    zero = cand("Z", [[0.0, 0.5, 0.0], [1.0, 0.5, 1.0]], n_eff=30)
    out = rank_candidates(S5bModel(**{**example("5b.input.json"), "candidates": [zero]}))
    assert "LIKELIHOOD_FLOORED" in (out.ranked + out.below_noise)[0].flags


def test_no_n_eff_means_no_noise_floor_and_is_never_ranked():
    out = rank_candidates(S5bModel(**{**example("5b.input.json"), "candidates": [cand("N", [[0.1, 0.8, 0.1], [0.9, 0.2, 0.9]], n_eff=None)]}))
    item = out.below_noise[0]
    assert "NO_N_EFF" in item.flags and item.eps_null_bits is None and item.above_noise is False


def test_default_order_is_cost_class_first_and_weights_can_reverse_it():
    out = rank_candidates(inp())
    assert [(i.cost_class, i.id) for i in out.ranked] == [("C1", "C-A"), ("C3", "C-E")]
    weighted = rank_candidates(inp(ordering="gain_per_cost", cost_weights={"C1": 8.0, "C3": 2.0}))
    assert [i.id for i in weighted.ranked] == ["C-E", "C-A"] and weighted.ranked[0].gain_per_cost == pytest.approx(0.0661)
    assert rank_candidates(inp(ordering="gain_per_cost")).ranked[0].id == "C-A"  # no weights: the fixed order stands


def test_rerun_is_identical():
    assert dump(rank_candidates(inp())) == dump(rank_candidates(inp()))


def test_adapters_pass_producer_numbers_with_units():
    s01 = candidates_from_s01_next([NextPhenotype("HP:0001083", "Ectopia lentis", 0.41)])
    assert s01[0].likelihood is None and s01[0].source_value["unit"].startswith("S01 bits") and s01[0].kind == "extra_hpo_terms"
    v = S04Variant(id="1-2000300-T-C", gene="SYNTHG2", tier="VUS", p_bayes=0.3, freq_state="RARE_RESOLVED",
                   vus_resolution=[{"evidence_code": "PS3/BS3", "info_gain_bits": 0.4, "p_reach_lp": 0.3}, {"evidence_code": "PS2/PM6", "info_gain_bits": 0.2}])
    s04 = candidates_from_s04([v], {v.id: 2})
    assert [c.kind for c in s04] == ["functional_assay", "parental_genotypes"] and [c.cost_class for c in s04] == ["C3", "C2"]
    assert s04[0].source_value == {"name": "info_gain_bits", "value": 0.4, "unit": "S04 units, not bits"} and s04[0].target_ranks == [2]


def test_second_allele_trigger_comes_from_a_recessive_gene_with_one_allele():
    from _util import resources
    from genoarch_reconcile import reconcile
    from genoarch_reconcile.models_s05 import S05Input

    res = reconcile(S05Input(**example("worked_case.input.json")), resources(), None)
    (c,) = second_allele_candidates(res.features)
    assert (c.kind, c.cost_class, c.target_ranks, c.tests_done_key) == ("second_allele_search", "C1", [1], "second_allele_search:SYNTHG101")
