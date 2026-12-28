"""S16-06 and S16-07: points, caps, ruleset registry, strengths, the sensitivity grid, attainable evidence and next-best tests; cross-checks against the
spec's CSV files (bf_points_crosscheck.csv, sample_size_dependence.csv)."""
from __future__ import annotations

import math

import pytest
from genoarch_pedigree import S16InputError
from genoarch_pedigree.engine import DEFAULT_PEN, LikelihoodEngine, Model
from genoarch_pedigree.rules import (
    CAP_NEGATIVE,
    LN350,
    RESOURCE_PINS,
    RULESETS,
    SUPPORTING_ODDS,
    criterion_for,
    jarvik_strength_single_family,
    parse_as_of,
    points_from_bf,
    ruleset_for,
    tavtigian_strength,
)
from genoarch_pedigree.segregation import (
    attainable_evidence,
    bayes_factor,
    grid_models,
    rank_tests,
    sensitivity,
)

from ._helpers import load_csv, nuclear, ped, person, syn_pedigree

AD = Model("AD", 1e-4, 0.0, {"adult": (0.01, 0.9, 0.9)})


def sibs(k: int):
    """The spec's `nuclear`: parents of unknown status and k affected children; the proband is the first child."""
    people = [person("1", sex="M"), person("2", sex="F")] + [person(str(3 + i), "1", "2", "U", "A") for i in range(k)]
    return ped(*people, proband="3")


def test_points_formula_and_truncation() -> None:
    assert SUPPORTING_ODDS == pytest.approx(350 ** (1 / 8), rel=1e-15) and LN350 == pytest.approx(math.log(350), rel=1e-15)
    assert points_from_bf(350 ** (4 / 8)) == 4.0 and points_from_bf(1.0) == 0.0
    assert points_from_bf(1.9777318479112207) == 0.9  # truncated toward zero to 0.1, never rounded up
    assert points_from_bf(59.485249310476426) == 5.0 and points_from_bf(1e30) == 5.0  # the cap
    assert points_from_bf(1e30, cap_pos=4.0) == 4.0
    assert points_from_bf(0.0) == CAP_NEGATIVE == -4.0 and points_from_bf(1e-30) == -4.0
    assert points_from_bf(0.7179007823368795) == -0.4  # toward zero for negative points as well
    assert points_from_bf(None) is None


@pytest.mark.parametrize(
    "points, strength",
    [(0.9, "None"), (1.0, "Supporting"), (1.9, "Supporting"), (2.0, "Moderate"), (3.9, "Moderate"), (4.0, "Strong"), (7.9, "Strong"), (8.0, "VeryStrong")],
)
def test_tavtigian_strength_from_points(points, strength) -> None:
    assert tavtigian_strength(points) == strength


@pytest.mark.parametrize(
    "bf, tier",
    [(1.0, "None"), (7.99, "None"), (8.0, "Supporting"), (15.9, "Supporting"), (16.0, "Moderate"), (31.9, "Moderate"), (32.0, "Strong"), (1000.0, "Strong"),
     (7.99999999993, "Supporting")],
)
def test_jarvik_single_family_tiers_with_a_relative_tolerance_of_1e_6(bf, tier) -> None:
    assert jarvik_strength_single_family(bf) == tier


def test_criterion_mapping_has_only_pp1_bs4_or_none() -> None:
    assert [criterion_for(x) for x in (-4.0, -1.0, -0.9, 0.0, 0.9, 1.0, 5.0)] == ["BS4", "BS4", "none", "none", "none", "PP1", "PP1"]


def test_ruleset_resolver_picks_the_rules_in_force_on_the_as_of_date() -> None:
    """AT-10 (the resolver half; the same BF is tested in test_run)."""
    assert RULESETS == (("2023-12-15", "clingen-2024", 5.0), ("2016-06-01", "jarvik-2016", 4.0))
    assert ruleset_for("2026-12-23")["id"] == "clingen-2024" and ruleset_for("2026-12-23")["cap_pos"] == 5.0
    assert ruleset_for("2023-12-15")["id"] == "clingen-2024" and ruleset_for("2023-12-14")["id"] == "jarvik-2016"
    assert ruleset_for("2020-01-01")["cap_pos"] == 4.0 and ruleset_for("2016-06-01")["id"] == "jarvik-2016"
    assert ruleset_for("2016-05-31") is None


def test_as_of_is_a_plain_calendar_date() -> None:
    assert parse_as_of("2020-01-01") == "2020-01-01" and parse_as_of("2024-02-29") == "2024-02-29"


@pytest.mark.parametrize(
    "bad", ["yesterday", "2020-13-01", "2020-02-30", "2023-02-29", 20200101, None, "", "2020-01-01T00:00", "2020-1-5", "2020-W01-1", "20200101"]
)
def test_bad_as_of_is_a_caller_error_that_names_the_path_not_the_value(bad) -> None:
    with pytest.raises(S16InputError) as error:
        parse_as_of(bad)
    assert error.value.code == "E_AS_OF" and error.value.path == "as_of" and "yesterday" not in str(error.value)


def test_resource_pins_name_their_versions_and_dates() -> None:
    assert len(RESOURCE_PINS) == 4
    for pin in RESOURCE_PINS:
        assert set(pin) == {"name", "version", "released", "retrieved_utc"} and pin["retrieved_utc"].endswith("Z")


def test_points_table_matches_the_spec_crosscheck_file() -> None:
    """bf_points_crosscheck.csv, rows of proband plus k affected carrier siblings (parents of unknown status). The file's points columns are computed from
    the fully penetrant factor (2^k), its penetrance 0.9 column is the factor at q = 1e-4, mu = 0."""
    checked = 0
    for row in load_csv("bf_points_crosscheck.csv"):
        if not row["informative_meioses_k"]:
            continue
        k = int(row["informative_meioses_k"])
        geno = {str(3 + i): "het" for i in range(k + 1)}
        bf = bayes_factor(LikelihoodEngine(sibs(k + 1), AD), geno, "3").bf
        assert bf == pytest.approx(float(row["bf_pen0.9_phenocopy0.01"]), rel=1e-9)
        full = bayes_factor(LikelihoodEngine(sibs(k + 1), Model("AD", 1e-8, 0.0, {"adult": (0.0, 1.0, 1.0)})), geno, "3").bf
        assert full == pytest.approx(float(row["two_pow_k"]), rel=1e-5)
        csv_full = float(row["bf_fully_penetrant"])
        points = points_from_bf(csv_full)
        assert points == pytest.approx(float(row["points_reported_capped_truncated"]), abs=1e-9)
        assert tavtigian_strength(points) == row["tavtigian_strength"]
        assert jarvik_strength_single_family(csv_full) == row["jarvik2016_single_family"]
        assert 8 * math.log(csv_full) / LN350 == pytest.approx(float(row["bayes_points_continuous"]), rel=1e-9)
        checked += 1
    assert checked == 6


def test_unaffected_relatives_move_the_factor_the_way_the_spec_table_shows() -> None:
    """The four rows of the spec cross-check file with one unaffected adult sibling typed ref or het, at penetrance 0.9 and 0.5."""
    rows = [r for r in load_csv("bf_points_crosscheck.csv") if r["scenario"].startswith("proband + 2 affected carrier sibs +")]
    assert len(rows) == 4
    for row in rows:
        penetrance = float(row["scenario"].rsplit("penetrance ", 1)[1])
        call = "ref" if "typed ref" in row["scenario"] else "het"
        people = [person("1", sex="M"), person("2", sex="F")] + [person(str(3 + i), "1", "2", "U", "A") for i in range(3)] + [person("6", "1", "2", "U", "N")]
        pedigree = ped(*people, proband="3")
        model = Model("AD", 1e-4, 0.0, {"adult": (0.01, penetrance, penetrance)})
        value = bayes_factor(LikelihoodEngine(pedigree, model), {"3": "het", "4": "het", "5": "het", "6": call}, "3").bf
        assert value == pytest.approx(float(row["bf_pen0.9_phenocopy0.01"]), rel=1e-9)
        assert points_from_bf(value) == pytest.approx(float(row["points_reported_capped_truncated"]), abs=1e-9)


def test_best_attainable_factor_grows_with_the_number_of_tested_affected_siblings() -> None:
    """sample_size_dependence.csv, column bf_max."""
    for row in load_csv("sample_size_dependence.csv"):
        k = int(row["k_tested_affected_sibs"])
        geno = {str(3 + i): "het" for i in range(k + 1)}
        assert bayes_factor(LikelihoodEngine(sibs(k + 1), AD), geno, "3").bf == pytest.approx(float(row["bf_max"]), rel=1e-9)


def test_bayes_factor_fields() -> None:
    result = bayes_factor(LikelihoodEngine(sibs(3), AD), {"3": "het", "4": "het", "5": "het"}, "3")
    assert result.status == "OK" and result.log10_bf == pytest.approx(math.log10(result.bf), rel=1e-12) and result.n_proband >= 0


def test_grid_has_36_settings_in_the_spec_order_for_ad() -> None:
    grid = grid_models(Model("AD", 1e-4, 1e-8, {"adult": (0.01, 0.9, 0.9)}))
    assert len(grid) == 36 and len({key for key, _ in grid}) == 36
    f1s, f0s, qs = {k[0] for k, _ in grid}, {k[1] for k, _ in grid}, {k[2] for k, _ in grid}
    assert f1s == {0.5, 0.7, 0.9, 0.99} and f0s == {0.001, 0.01, 0.05} and qs == {1e-5, 1e-4, 1e-3} and {m.q for _, m in grid} == qs
    assert [k for k, _ in grid][:3] == [(0.5, 0.001, 1e-5), (0.5, 0.001, 1e-4), (0.5, 0.001, 1e-3)]  # f1 outermost, then f0, then q


def test_sensitivity_reports_the_worst_and_best_case_over_the_grid() -> None:
    pedigree = syn_pedigree()
    geno = {"S2": "het", "S3": "het", "S4": "ref", "S5": "ref", "S6": "het", "S7": "het", "S8": "ref"}
    result = sensitivity(pedigree, Model("AD", 1e-4, 1e-8, {"adult": (0.01, 0.9, 0.9)}), geno, "S6")
    assert result["n"] == 36 and result["bf_min"] == pytest.approx(11.159158073165369, rel=1e-9)
    assert result["bf_max"] == pytest.approx(31.398704693891517, rel=1e-9)
    assert result["bf_min"] <= 25.8286634820937 <= result["bf_max"]


@pytest.mark.parametrize("mode", ["AR", "XL"])
def test_the_grid_for_other_modes_is_an_unverified_analogue_with_the_same_size(mode) -> None:
    grid = grid_models(Model(mode, 1e-4, 1e-8, DEFAULT_PEN[mode]))
    assert len(grid) == 36


def test_attainable_evidence_is_exact_for_small_families_and_seeded_otherwise() -> None:
    pedigree = syn_pedigree()
    geno = {"S2": "het", "S3": "het", "S4": "ref", "S5": "ref", "S6": "het", "S7": "het", "S8": "ref"}
    engine = LikelihoodEngine(pedigree, Model("AD", 1e-4, 1e-8, {"adult": (0.01, 0.9, 0.9)}))
    tested = ["S2", "S3", "S4", "S5", "S7", "S8"]
    exact = attainable_evidence(engine, geno, "S6", tested)
    assert exact.method == "exact" and exact.n_patterns == 64 and exact.bf_max == pytest.approx(25.8286634820937, rel=1e-9)
    sampled = attainable_evidence(engine, geno, "S6", tested, max_exact_patterns=10, samples=50, seed=3)
    again = attainable_evidence(engine, geno, "S6", tested, max_exact_patterns=10, samples=50, seed=3)
    assert sampled.method != "exact" and sampled == again and sampled.bf_max <= exact.bf_max * (1 + 1e-9)


def test_next_best_tests_are_ranked_by_expected_log10_gain() -> None:
    pedigree = syn_pedigree()
    geno = {"S2": "het", "S3": "het", "S4": "ref", "S5": "ref", "S6": "het", "S7": "het", "S8": "ref"}
    ranked = rank_tests(LikelihoodEngine(pedigree, Model("AD", 1e-4, 1e-8, {"adult": (0.01, 0.9, 0.9)})), geno, "S6")
    assert [r["id"] for r in ranked] == ["S9", "S1"]
    assert [r["needs"] for r in ranked] == ["genotype", "phenotype_and_genotype"]
    assert ranked[0]["expected_log10_bf_gain"] == pytest.approx(0.1679054499368553, rel=1e-6)
    assert ranked[1]["expected_log10_bf_gain"] == pytest.approx(0.0014108647670423302, rel=1e-6)
    gains = [r["expected_log10_bf_gain"] for r in ranked]
    assert gains == sorted(gains, reverse=True)
    assert all(0.0 <= r["p_reach_supporting"] <= 1.0 + 1e-9 for r in ranked)


def test_an_untyped_nuclear_family_gets_a_ranking_over_everyone_not_typed() -> None:
    pedigree = nuclear(3)
    engine = LikelihoodEngine(pedigree, AD)
    ranked = rank_tests(engine, {"C1": "het", "C2": "het"}, "C1")
    assert {r["id"] for r in ranked} == {"F", "M", "C3"}
