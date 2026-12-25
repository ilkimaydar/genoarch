"""S03 section 4.2 and 5: the exact frequency rule, its thresholds, its states and the conformal risk control arithmetic. SYNTHETIC counts only."""

import math

import pytest
from genoarch_annotate import freq


def _binomial_cdf(k: int, n: int, p: float) -> float:
    """P(X <= k) for X ~ Binomial(n, p), summed in log space. An independent check of the incomplete-beta route."""
    if p <= 0.0:
        return 1.0
    if p >= 1.0:
        return 1.0 if k >= n else 0.0
    total = 0.0
    for i in range(0, k + 1):
        log_pmf = math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * math.log(p) + (n - i) * math.log1p(-p)
        total += math.exp(log_pmf)
    return total


# --- AN_req(T) = ceil(ln 0.05 / ln(1 - T)), S03 section 4.2 ----------------------------------------------------------------
@pytest.mark.parametrize(
    "threshold, expected",
    [(2e-2, 149), (1e-3, 2995), (1e-4, 29956), (1e-5, 299572)],  # the four numbers printed in S03 section 4.2
)
def test_an_required_matches_the_spec_table(threshold, expected):
    assert freq.an_required(threshold) == expected


def test_an_required_is_the_smallest_adequate_count():
    for threshold in (5e-3, 1e-3, 5.556e-5, 2e-3):
        n = freq.an_required(threshold)
        assert (1.0 - threshold) ** n <= 0.05  # absence in n alleles would be at most 5 percent likely at frequency T
        assert (1.0 - threshold) ** (n - 1) > 0.05


def test_an_required_for_the_dominant_example_is_53922():
    threshold = freq.max_credible_af(0.0005, 0.2, 0.9)
    assert freq.round_sig(threshold, 4) == 5.556e-5
    assert freq.an_required(threshold) == 53922
    assert freq.controls_needed(9000, 53922) == 22461  # (53,922 - 9,000) / 2, rounded up, the controls the abstention asks for


@pytest.mark.parametrize("bad", [0.0, 1.0, -0.1, 1.5])
def test_an_required_rejects_a_threshold_outside_the_open_interval(bad):
    with pytest.raises(ValueError):
        freq.an_required(bad)


# --- exact one-sided Clopper-Pearson bounds ----------------------------------------------------------------------------------
def test_bounds_at_the_edges_have_closed_forms():
    assert freq.lower_bound(0, 1000) == 0.0
    assert freq.upper_bound(1000, 1000) == 1.0
    assert freq.upper_bound(0, 1000) == pytest.approx(1.0 - 0.05 ** (1.0 / 1000), rel=1e-12)
    assert freq.lower_bound(1000, 1000) == pytest.approx(0.05 ** (1.0 / 1000), rel=1e-12)


@pytest.mark.parametrize("ac, an", [(0, 9000), (2, 9000), (6, 9000), (300, 120000), (1, 40), (17, 2000)])
def test_upper_and_lower_bounds_hit_their_binomial_tail(ac, an):
    upper = freq.upper_bound(ac, an)
    assert _binomial_cdf(ac, an, upper) == pytest.approx(0.05, abs=2e-9)  # P(X <= ac | ub) = alpha
    if ac > 0:
        lower = freq.lower_bound(ac, an)
        assert 1.0 - _binomial_cdf(ac - 1, an, lower) == pytest.approx(0.05, abs=2e-9)  # P(X >= ac | lb) = alpha
        assert lower < ac / an < upper


def test_bounds_with_the_numbers_of_the_worked_example():
    assert freq.round_sig(freq.upper_bound(0, 9000), 4) == 3.328e-4
    assert freq.round_sig(freq.lower_bound(6, 9000), 4) == 2.904e-4
    assert freq.round_sig(freq.upper_bound(6, 9000), 4) == 1.315e-3
    assert freq.round_sig(freq.lower_bound(300, 120000), 4) == 2.268e-3


def test_bounds_are_monotone_in_the_count():
    uppers = [freq.upper_bound(ac, 5000) for ac in range(0, 30)]
    lowers = [freq.lower_bound(ac, 5000) for ac in range(0, 30)]
    assert uppers == sorted(uppers) and lowers == sorted(lowers)


@pytest.mark.parametrize("ac, an", [(-1, 10), (11, 10)])
def test_bounds_refuse_impossible_counts(ac, an):
    with pytest.raises(ValueError):
        freq.upper_bound(ac, an)


def test_no_alleles_means_vacuous_bounds():
    assert (freq.lower_bound(0, 0), freq.upper_bound(0, 0)) == (0.0, 1.0)


def test_round_sig_keeps_four_significant_digits():
    assert freq.round_sig(0.000333312, 4) == 3.333e-4
    assert freq.round_sig(0.0, 4) == 0.0
    assert freq.round_sig(123456.0, 4) == 123500.0


# --- thresholds ----------------------------------------------------------------------------------------------------------------
def test_max_credible_af_formula():
    assert freq.max_credible_af(0.001, 0.5, 1.0) == pytest.approx(0.00025)
    assert freq.max_credible_af(0.001, 0.5, 0.5) == pytest.approx(0.0005)


@pytest.mark.parametrize("args", [(0.0, 0.5, 0.5), (0.1, 0.0, 0.5), (0.1, 0.5, 0.0), (0.1, 1.5, 0.5), (0.1, 0.5, 1.5)])
def test_max_credible_af_refuses_values_outside_their_range(args):
    with pytest.raises(ValueError):
        freq.max_credible_af(*args)


def test_default_thresholds_are_the_documented_ones():
    assert freq.choose_threshold("1", "G", False)[0] == 1e-3
    assert freq.choose_threshold("1", "G", True)[0] == 2e-2  # candidate compound heterozygous pair
    assert freq.choose_threshold("MT", None, False)[0] == 2e-3
    threshold, basis = freq.choose_threshold(
        "1", "GENE_A", False, [{"gene": "GENE_A", "moi": "AD", "prevalence": 0.0005, "allelic_contribution": 0.2, "penetrance": 0.9}]
    )
    assert freq.round_sig(threshold, 4) == 5.556e-5
    assert basis  # the basis says where the number came from


# --- states, in the documented order --------------------------------------------------------------------------------------------
T = 1e-3


def test_common_when_the_lower_bound_exceeds_the_threshold_in_a_weighted_group():
    result = freq.classify({"nfe": (300, 120000)}, {"nfe": 1.0}, T)
    assert result.state == "COMMON" and result.common_groups == ("nfe",)


def test_rare_resolved_needs_enough_alleles_and_a_low_upper_bound():
    result = freq.classify({"nfe": (0, 120000)}, {"nfe": 1.0}, T)
    assert result.state == "RARE_RESOLVED" and result.alleles_short == {"nfe": 0}


def test_unresolved_ancestry_when_a_required_group_is_short():
    result = freq.classify({"nfe": (0, 1000)}, {"nfe": 1.0}, T)
    assert result.state == "UNRESOLVED_ANCESTRY"
    assert result.alleles_short == {"nfe": 1995}  # 2,995 - 1,000


def test_unresolved_sparse_when_alleles_suffice_but_the_upper_bound_is_above_t():
    result = freq.classify({"nfe": (6, 9000)}, {"nfe": 1.0}, T)
    assert result.state == "UNRESOLVED_SPARSE"


def test_unknown_ancestry_requires_every_group_not_just_the_commonest():
    only_nfe = freq.classify({"nfe": (0, 120000)}, None, T)
    assert only_nfe.state == "UNRESOLVED_ANCESTRY"
    assert only_nfe.alleles_short["afr"] == 2995 and only_nfe.alleles_short["nfe"] == 0
    everywhere = freq.classify({g: (0, 120000) for g in ("afr", "amr", "eas", "mid", "nfe", "sas")}, None, T)
    assert everywhere.state == "RARE_RESOLVED"


def test_absence_of_a_group_is_not_absence_of_the_variant():
    assert freq.classify({}, {"nfe": 1.0}, T).state == "UNRESOLVED_ANCESTRY"
    assert freq.classify({"nfe": (0, 0)}, {"nfe": 1.0}, T).state == "UNRESOLVED_ANCESTRY"


def test_contract_shape_rounds_to_four_significant_digits():
    contract = freq.classify({"nfe": (6, 9000)}, {"nfe": 1.0}, T).to_contract()
    assert contract["groups"]["nfe"] == {"ac": 6, "an": 9000, "lb95": 0.0002904, "ub95": 0.001315}
    assert contract["T"] == 0.001 and contract["an_required"] == 2995 and contract["state"] == "UNRESOLVED_SPARSE"


def test_state_counts_cover_every_state():
    results = [freq.classify({"nfe": (300, 120000)}, {"nfe": 1.0}, T), freq.classify({"nfe": (0, 1000)}, {"nfe": 1.0}, T)]
    counts = freq.state_counts(results)
    assert counts == {"COMMON": 1, "RARE_RESOLVED": 0, "UNRESOLVED_ANCESTRY": 1, "UNRESOLVED_SPARSE": 0}


# --- conformal risk control arithmetic (S03 section 5) -------------------------------------------------------------------------
def test_crc_needs_at_least_nineteen_cases_to_say_anything():
    assert freq.crc_max_misses(18) is None
    assert freq.crc_max_misses(19) == 0
    assert freq.crc_max_misses(100) == 4


def test_calibration_below_one_hundred_cases_gives_no_guarantee():
    verdict = freq.calibrate_stratum("de_novo", [0.0] * 42, 1e-3)
    assert verdict["guarantee"] == "none"
    assert verdict["n_cal"] == 42 and verdict["lambda_hat"] is None and verdict["alpha_spent"] is None


def test_calibration_with_enough_cases_reports_the_stratum_and_its_lambda():
    verdict = freq.calibrate_stratum("de_novo", [0.0] * 150, 1e-3)
    assert verdict["guarantee"] == "stratum" and verdict["n_cal"] == 150 and verdict["lambda_hat"] is not None
    assert verdict["alpha_spent"] == 0.05
