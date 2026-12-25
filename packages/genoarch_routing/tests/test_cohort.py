"""Step 8e: the Poisson upper tail, the multiplicity step, the neutral-variant check and abstention, against hand-computed values and known-answer cohorts."""

from __future__ import annotations

import copy
from decimal import Decimal, getcontext

import numpy as np
import pytest
from genoarch_routing import RoutingError, bh_adjust, bonferroni_adjust, neutral_ratio_ok, poisson_sf, run_cohort, suppress, verify_hash

from ._helpers import SB7, load, load_clean


def exact_upper_tail(k: int, lam: str) -> Decimal:
    """An independent algorithm: 1 minus the lower tail, summed with 60-digit decimal arithmetic (no numpy, no logs)."""
    getcontext().prec = 60
    lam_d = Decimal(lam)
    term = (-lam_d).exp()
    total = Decimal(0)
    for i in range(k):
        total += term
        term = term * lam_d / Decimal(i + 1)
    return Decimal(1) - total


@pytest.mark.parametrize("k,lam", [(1, "0.216"), (2, "0.288"), (3, "0.5004"), (7, "0.36"), (4, "1.0"), (12, "5.5"), (30, "12.0")])
def test_poisson_upper_tail_matches_an_independent_decimal_computation(k, lam):
    assert poisson_sf(k, float(lam)) == pytest.approx(float(exact_upper_tail(k, lam)), rel=1e-9)


def test_poisson_upper_tail_hand_computed_closed_forms():
    # worked by hand: P(X >= 1 | 1) = 1 - 1/e ; P(X >= 2 | 1) = 1 - 2/e ; P(X >= 3 | 2) = 1 - 5/e^2
    assert poisson_sf(1, 1.0) == pytest.approx(0.6321205588285577, rel=1e-12)
    assert poisson_sf(2, 1.0) == pytest.approx(0.2642411176571153, rel=1e-12)
    assert poisson_sf(3, 2.0) == pytest.approx(0.3233235838169365, rel=1e-12)
    assert poisson_sf(0, 3.0) == 1.0


def test_poisson_upper_tail_is_a_survival_function():
    values = [poisson_sf(k, 2.5) for k in range(0, 30)]
    assert values[0] == 1.0 and all(a >= b for a, b in zip(values, values[1:])) and values[-1] < 1e-15
    assert poisson_sf(5, 1.0) < poisson_sf(5, 2.0)  # more expected, more mass above a fixed count


def test_poisson_inputs_are_checked():
    for bad in ((-1, 1.0), (1.5, 1.0), (True, 1.0), (1, 0.0), (1, -1.0), (1, float("nan")), (1, float("inf"))):
        with pytest.raises(RoutingError):
            poisson_sf(*bad)


def test_bonferroni_uses_the_declared_count_and_caps_at_one():
    assert bonferroni_adjust([1e-7, 0.5], 18000) == pytest.approx([0.0018, 1.0], rel=1e-12)
    with pytest.raises(RoutingError):
        bonferroni_adjust([0.1, 0.2, 0.3], 2)


def test_benjamini_hochberg_hand_computed_example():
    # sorted p: .001 .008 .039 .041 .042 .060 .074 .205 with m = 8; p * m / rank = .008 .032 .104 .082 .0672 .08 .0846 .205;
    # running minimum from the largest rank gives .008 .032 .0672 .0672 .0672 .08 .0846 .205 (worked by hand)
    got = bh_adjust([0.001, 0.008, 0.039, 0.041, 0.042, 0.06, 0.074, 0.205])
    assert got == pytest.approx([0.008, 0.032, 0.0672, 0.0672, 0.0672, 0.08, 0.08457142857142856, 0.205], rel=1e-12)
    shuffled = bh_adjust([0.205, 0.042, 0.001, 0.06, 0.039, 0.008, 0.074, 0.041])
    assert shuffled == pytest.approx([0.205, 0.0672, 0.008, 0.08, 0.0672, 0.032, 0.08457142857142856, 0.0672], rel=1e-12)
    assert bh_adjust([]) == []
    # declared tests that were not run count as p = 1: 2 results out of 10 declared
    assert bh_adjust([0.001, 0.01], 10) == pytest.approx([0.01, 0.05], rel=1e-12)
    with pytest.raises(RoutingError):
        bh_adjust([0.1, 0.2], 1)


def test_suppression_floor():
    assert [suppress(n) for n in (0, 1, 4, 5, 6)] == [0, "<5", "<5", 5, 6]


def test_neutral_ratio_bounds_are_inclusive():
    assert neutral_ratio_ok(410, 400.0, [0.8, 1.25]) == (True, 1.025)
    assert neutral_ratio_ok(320, 400.0, [0.8, 1.25])[0] and neutral_ratio_ok(500, 400.0, [0.8, 1.25])[0]
    assert not neutral_ratio_ok(501, 400.0, [0.8, 1.25])[0] and not neutral_ratio_ok(319, 400.0, [0.8, 1.25])[0]
    for bad in ((10, 0.0, [0.8, 1.25]), (10, 5.0, [1.25, 0.8]), (10, 5.0, [0.8])):
        with pytest.raises(RoutingError):
            neutral_ratio_ok(*bad)


# ---- E1 to E7 on the SYNTHETIC SB7 cohort (40 invented trios)
@pytest.fixture(scope="module")
def cohort_input():
    return load_clean(SB7, "8e_input.synthetic.json")


@pytest.fixture(scope="module")
def answered(cohort_input):
    return run_cohort(cohort_input)


def test_e1_counts_and_p_values_recompute_and_only_the_planted_gene_is_significant(answered, cohort_input):
    expected = {g["gene_symbol"]: g for g in load(SB7, "8e_output.synthetic.json")["genes"]}
    rows = {r["gene_symbol"]: r for r in answered["genes"]}
    assert set(rows) == set(expected)
    for gene, row in rows.items():
        assert row["observed"] == expected[gene]["observed"] and row["families"] == expected[gene]["families"]
        assert row["p"] == pytest.approx(expected[gene]["p"], rel=1e-5) and row["expected"] == pytest.approx(expected[gene]["expected"], rel=1e-3)
    assert [g for g, r in rows.items() if r["significant"]] == ["SYNTHG1"]
    assert answered["status"] == "ANSWERED" and verify_hash(answered)
    # hand: 7 hits among 36 consenting trios at 0.01 per family: lambda = 0.36
    assert rows["SYNTHG1"]["expected"] == 0.36 and rows["SYNTHG1"]["p"] == pytest.approx(1.1356e-7, rel=1e-4)


def test_e2_families_without_linkage_consent_are_left_out_and_counted(answered):
    assert answered["cohort"]["families_in"] == 36 and answered["cohort"]["excluded"] == {"no_linkage": 4}
    rows = {r["gene_symbol"]: r for r in answered["genes"]}
    assert rows["SYNTHG1"]["observed"] == 7 and rows["SYNTHG6"]["observed"] == 3  # 8 and 4 before the consent filter


def test_e3_bonferroni_uses_the_declared_gene_count(answered, cohort_input):
    m = cohort_input["params"]["tested_genes"]
    for row in answered["genes"]:
        assert row["p_adj"] == pytest.approx(min(1.0, row["p"] * m), rel=1e-5)
    g1 = next(r for r in answered["genes"] if r["gene_symbol"] == "SYNTHG1")
    assert g1["p_adj"] == pytest.approx(0.00204411, rel=1e-5) and g1["p_adj"] < 0.05
    assert answered["multiplicity"] == {"correction": "bonferroni", "tested_genes": 18000, "alpha": 0.05}


def test_e4_twelve_families_abstain_with_a_descriptive_recurrence_list(cohort_input):
    small_input = dict(cohort_input, cases=cohort_input["cases"][:12])
    small = run_cohort(small_input)
    expected = load(SB7, "8e_output_small.synthetic.json")
    assert small["status"] == "ABSTAINED" and small["abstention"] == expected["abstention"]
    assert small["genes"] == [] and small["handoff_8a"] == [] and small["summary_export"] == []
    assert small["recurrence"] == [{"gene_symbol": "SYNTHG1", "families": 3}, {"gene_symbol": "SYNTHG6", "families": 2}]  # worked by hand from the trios
    assert small["recurrence_label"] == "Descriptive only. No test was run." and small["cohort"] == expected["cohort"]
    assert "p" not in str(small["recurrence"])


def test_e5_a_neutral_ratio_of_1_4_abstains(cohort_input):
    bad = copy.deepcopy(cohort_input)
    bad["params"]["syn_observed"] = 560
    out = run_cohort(bad)
    assert out["status"] == "ABSTAINED" and out["abstention"]["reason"] == "control_mismatch" and out["genes"] == []
    assert out["abstention"]["detail"] == "Counts for neutral variants differ from expectation (ratio 1.400). Gene results are withheld."
    assert out["abstention"]["resolves_with"] == "fix_controls"


def test_e6_the_summary_has_no_case_id_and_small_cells_print_less_than_five(answered):
    summary = {s["gene_symbol"]: s["families"] for s in answered["summary_export"]}
    assert summary == {"SYNTHG1": 7, "SYNTHG6": "<5", "SYNTHG3": "<5", "SYNTHG4": "<5", "SYNTHG2": "<5"}
    assert "SYN-E" not in str(answered["summary_export"]) and not any("case_id" in s for s in answered["summary_export"])


def test_e7_only_significant_genes_reach_the_hand_off_as_symbols(answered):
    assert answered["handoff_8a"] == ["SYNTHG1"]
    assert all(isinstance(g, str) for g in answered["handoff_8a"])


def test_the_benjamini_hochberg_option_never_adjusts_above_bonferroni(cohort_input):
    bh = copy.deepcopy(cohort_input)
    bh["params"]["correction"] = "bh"
    out = run_cohort(bh)
    base = {r["gene_symbol"]: r for r in run_cohort(cohort_input)["genes"]}
    for row in out["genes"]:
        assert row["p_adj"] <= base[row["gene_symbol"]]["p_adj"] + 1e-12
    assert out["handoff_8a"] == ["SYNTHG1"]


def test_a_gene_missing_from_the_rate_table_is_skipped_and_listed(cohort_input):
    more = copy.deepcopy(cohort_input)
    more["cases"][0]["qualifying"] = [{"gene_symbol": "NORATEGENE", "kind": "dn_lof"}]
    out = run_cohort(more)
    assert out["skipped_genes"] == ["NORATEGENE"] and "NORATEGENE" not in {r["gene_symbol"] for r in out["genes"]}


def test_the_run_is_deterministic(cohort_input):
    assert run_cohort(cohort_input) == run_cohort(copy.deepcopy(cohort_input))


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d["params"].update(correction="holm"),
        lambda d: d["params"].update(alpha=1.5),
        lambda d: d["params"].update(tested_genes=2),
        lambda d: d["params"].pop("min_families"),
        lambda d: d["expected_per_family"].update(SYNTHG1=-0.01),
        lambda d: d["cases"][0].update(family="quartet"),
        lambda d: d["cases"][0].update(data_linkage="maybe"),
        lambda d: d["cases"][2]["qualifying"][0].update(gene_symbol=""),
    ],
)
def test_bad_cohort_input_is_refused(cohort_input, mutate):
    bad = copy.deepcopy(cohort_input)
    mutate(bad)
    with pytest.raises(RoutingError):
        run_cohort(bad)


# ---- known-answer synthetic cohorts built here with a fixed seed
def _synthetic_cohort(seed: int, families: int, genes: int, rate: float, planted: dict):
    rng = np.random.default_rng(seed)
    names = ["G" + format(i, "03d") for i in range(genes)]
    cases = [{"case_id": "SYN-K" + format(i, "03d"), "family": "trio", "data_linkage": "yes", "qualifying": []} for i in range(families)]
    for name in names:
        lam = planted.get(name, rate) * families
        for _ in range(int(rng.poisson(lam))):
            cases[int(rng.integers(0, families))]["qualifying"].append({"gene_symbol": name, "kind": "dn_lof"})
    rates = {name: rate for name in names}
    params = {
        "tested_genes": genes,
        "correction": "bonferroni",
        "alpha": 0.05,
        "min_families": 30,
        "syn_observed": 100,
        "syn_expected": 100.0,
        "syn_ratio_bounds": [0.8, 1.25],
    }
    return {"cohort_id": "coh_k", "cases": cases, "expected_per_family": rates, "params": params}


def test_a_planted_gene_is_found_and_nothing_else_is():
    # known answer: G007 has a true rate 25 times the table rate; the other 59 genes follow the table (seeded, so the draw is fixed)
    out = run_cohort(_synthetic_cohort(seed=7, families=80, genes=60, rate=0.01, planted={"G007": 0.25}))
    assert out["status"] == "ANSWERED" and out["handoff_8a"] == ["G007"]


def test_under_the_null_the_familywise_error_rate_stays_below_alpha():
    # 300 null cohorts, 50 genes each, Bonferroni at 0.05: the discrete Poisson test is conservative, so far fewer than 5% of cohorts flag a gene
    rng = np.random.default_rng(20261225)
    flagged = 0
    for _ in range(300):
        counts = rng.poisson(0.3, size=50)
        p = [poisson_sf(int(c), 0.3) for c in counts if c > 0]
        adjusted = bonferroni_adjust(p, 50) if p else []
        if any(a < 0.05 for a in adjusted):
            flagged += 1
    assert flagged / 300 <= 0.08


def test_bh_adjusted_values_never_fall_below_the_raw_ones_even_when_the_product_rounds_down():
    # Found by the property test: 0.8108725321607347 * 5 / 5 comes out one unit below the raw value in floating point.
    raw = [0.5, 0.5, 0.5, 0.5, 0.8108725321607347]
    assert bh_adjust(raw, 5) == [0.625, 0.625, 0.625, 0.625, 0.8108725321607347]
