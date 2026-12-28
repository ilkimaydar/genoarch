"""The numpy-only statistics against exact sums, closed forms, hand-computed values and the numbers that S07 sections 4 and 5 print."""

import math

import numpy as np
import pytest
from genoarch_omics import betainc, binom_cdf, cp_lower, cp_upper, entropy_bits, nb_cdf, nb_power_lower
from genoarch_omics.stats import betaincinv, binom_critical_lower, binom_power_lower, nb_critical_lower

A_TEST = 0.05 / 3  # S07 worked example: K = 3 pre-specified tests


def exact_binom_cdf(k: int, n: int, p: float) -> float:
    return float(sum(math.comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(0, k + 1)))


def exact_nb_cdf(k: int, mu: float, phi: float) -> float:
    size = 1.0 / phi
    prob = size / (size + mu)
    counts = np.arange(0, k + 1)
    log_pmf = np.array([math.lgamma(c + size) - math.lgamma(size) - math.lgamma(c + 1) for c in counts]) + size * math.log(prob) + counts * math.log1p(-prob)
    return float(np.exp(log_pmf).sum())


def test_betainc_closed_forms():
    assert betainc(1, 1, 0.37) == pytest.approx(0.37, abs=1e-14)
    assert betainc(1, 4, 0.3) == pytest.approx(1 - 0.7**4, abs=1e-14)
    assert betainc(3, 1, 0.3) == pytest.approx(0.3**3, abs=1e-14)
    assert betainc(2.5, 3.5, 0.4) == pytest.approx(1 - betainc(3.5, 2.5, 0.6), abs=1e-13)
    assert betainc(2, 3, 0.0) == 0.0 and betainc(2, 3, 1.0) == 1.0


def test_betainc_rejects_bad_parameters():
    with pytest.raises(ValueError):
        betainc(0.0, 1.0, 0.5)
    with pytest.raises(ValueError):
        betainc(1.0, -1.0, 0.5)
    with pytest.raises(ValueError):
        betaincinv(1.5, 1.0, 1.0)


def test_betaincinv_inverts_betainc():
    for a, b in ((1.0, 1.0), (3.0, 7.0), (34.0, 7.0), (0.5, 0.5)):
        for p in (0.01, 0.1, 0.5, 0.9, 0.99):
            assert betainc(a, b, betaincinv(p, a, b)) == pytest.approx(p, abs=1e-12)
    assert betaincinv(0.0, 2.0, 2.0) == 0.0 and betaincinv(1.0, 2.0, 2.0) == 1.0


def test_binomial_hand_computed():
    assert binom_cdf(3, 8, 0.5) == pytest.approx(93 / 256, abs=1e-14)  # (1 + 8 + 28 + 56) / 256 by hand
    assert binom_cdf(0, 8, 0.2) == pytest.approx(0.8**8, abs=1e-14)
    assert binom_cdf(-1, 8, 0.2) == 0.0 and binom_cdf(8, 8, 0.2) == 1.0 and binom_cdf(2, 8, 0.0) == 1.0 and binom_cdf(2, 8, 1.0) == 0.0


@pytest.mark.parametrize("n", [1, 2, 5, 17, 40, 100])
@pytest.mark.parametrize("p", [0.05, 0.2, 0.5, 0.93])
def test_binomial_matches_exact_sum(n, p):
    for k in range(0, n + 1, max(1, n // 7)):
        assert binom_cdf(k, n, p) == pytest.approx(exact_binom_cdf(k, n, p), abs=1e-11)


def test_negative_binomial_hand_computed_geometric_case():
    # phi = 1 gives size 1, the geometric distribution: P(X <= k) = 1 - (mu / (1 + mu)) ** (k + 1). mu = 3, k = 2: 1 - 0.75 ** 3 = 0.578125.
    assert nb_cdf(2, 3.0, 1.0) == pytest.approx(0.578125, abs=1e-13)
    assert nb_cdf(0, 3.0, 1.0) == pytest.approx(0.25, abs=1e-13)
    assert nb_cdf(-1, 3.0, 1.0) == 0.0 and nb_cdf(5, 0.0, 0.5) == 1.0


@pytest.mark.parametrize("mu", [0.5, 3.0, 30.0, 380.0])
@pytest.mark.parametrize("phi", [0.02, 0.1, 1.0])
def test_negative_binomial_matches_exact_sum(mu, phi):
    for k in (0, 1, int(mu / 2), int(mu), int(mu * 1.5) + 2):
        assert nb_cdf(k, mu, phi) == pytest.approx(exact_nb_cdf(k, mu, phi), abs=1e-10)


def test_distribution_inputs_are_checked():
    with pytest.raises(ValueError):
        nb_cdf(1, -1.0, 0.1)
    with pytest.raises(ValueError):
        nb_cdf(1, 1.0, 0.0)
    with pytest.raises(ValueError):
        binom_cdf(1, 5, 1.5)


def test_s07_power_table_section_4():
    # S07 section 4: alpha 0.05 / 3 and a 50 percent reduction. phi 0.02: 0.278, 0.653, 0.932, 0.991; phi 0.10: 0.075, 0.245, 0.340, 0.393.
    low = [round(nb_power_lower(mu, 0.5, 0.02, A_TEST)[1], 3) for mu in (10, 30, 100, 400)]
    high = [round(nb_power_lower(mu, 0.5, 0.10, A_TEST)[1], 3) for mu in (10, 30, 100, 400)]
    assert low == [0.278, 0.653, 0.932, 0.991]
    assert high == [0.075, 0.245, 0.340, 0.393]


def test_s07_worked_example_values():
    crit, power = nb_power_lower(380.0, 0.5, 0.02, A_TEST)
    assert round(power, 4) == 0.9907  # c1 expression, model power
    assert round(nb_cdf(371, 380.0, 0.02), 4) == 0.4592  # the raw p of the 371 observed counts
    assert crit == nb_critical_lower(380.0, 0.02, A_TEST)
    assert round(binom_cdf(3, 8, 0.5), 4) == 0.3633  # c1 allelic raw p
    crit8, power8 = binom_power_lower(8, 0.2, A_TEST)
    assert (crit8, round(power8, 4)) == (0, 0.1678)  # 8 reads: 0.8 ** 8
    assert round(binom_power_lower(40, 0.2, A_TEST)[1], 4) == 0.9568  # 40 reads, the example's next evidence


def test_critical_values_are_the_largest_count_within_alpha():
    for n in (8, 20, 40):
        crit = binom_critical_lower(n, A_TEST)
        assert binom_cdf(crit, n, 0.5) <= A_TEST < binom_cdf(crit + 1, n, 0.5)
    assert binom_critical_lower(3, 0.001) == -1  # even zero alt reads of three is not rare enough
    assert binom_power_lower(3, 0.2, 0.001) == (-1, 0.0)
    assert nb_critical_lower(5.0, 0.5, 1e-9) == -1 or nb_cdf(nb_critical_lower(5.0, 0.5, 1e-9), 5.0, 0.5) <= 1e-9


def test_clopper_pearson_closed_forms():
    for n in (1, 10, 20, 40, 60):
        assert cp_lower(n, n) == pytest.approx(0.1 ** (1 / n), abs=1e-12)  # P(X >= n) = p ** n = 0.1
        assert cp_upper(0, n) == pytest.approx(1 - 0.1 ** (1 / n), abs=1e-12)  # P(X <= 0) = (1 - p) ** n = 0.1
    assert cp_lower(0, 10) == 0.0 and cp_upper(10, 10) == 1.0
    assert cp_lower(1, 2) == pytest.approx(1 - math.sqrt(0.9), abs=1e-12)  # 1 - (1 - p) ** 2 = 0.1
    assert cp_upper(1, 2) == pytest.approx(math.sqrt(0.9), abs=1e-12)  # P(X <= 1) = 1 - p ** 2 = 0.1


def test_clopper_pearson_section_5_values():
    # S07 section 5: at 80 percent observed detection the one-sided 90 percent lower bounds are 0.550 (n 10), 0.639 (20), 0.675 (30), 0.709 (50), 0.739 (100).
    got = {n: round(cp_lower(int(0.8 * n), n), 3) for n in (10, 20, 30, 50, 100)}
    assert got == {10: 0.550, 20: 0.639, 30: 0.675, 50: 0.709, 100: 0.739}
    # "a lower bound of 0.6 needs 15 pairs and 0.7 needs 45"
    assert cp_lower(int(0.8 * 15), 15) >= 0.6 > cp_lower(int(0.8 * 10), 10)
    assert cp_lower(int(0.8 * 45), 45) >= 0.7 > cp_lower(int(0.8 * 40), 40)


def test_clopper_pearson_worked_example_cells():
    assert round(cp_lower(34, 40), 3) == 0.752 or round(cp_lower(34, 40), 4) == 0.7515  # S07: "bound 0.752"
    assert round(cp_upper(4, 120), 4) == 0.0655  # S07_output.synthetic.json, c3 f_hi
    assert round(cp_lower(3, 200), 4) == 0.0055  # the f_lo that the example prints for c1


def test_clopper_pearson_is_monotone_and_ordered():
    for n in (10, 40):
        lower = [cp_lower(k, n) for k in range(n + 1)]
        upper = [cp_upper(k, n) for k in range(n + 1)]
        assert lower == sorted(lower) and upper == sorted(upper)
        assert all(low <= k / n <= up for k, (low, up) in enumerate(zip(lower, upper)))


def test_clopper_pearson_rejects_bad_counts():
    with pytest.raises(ValueError):
        cp_lower(5, 4)
    with pytest.raises(ValueError):
        cp_upper(-1, 4)
    with pytest.raises(ValueError):
        cp_lower(0, 0)


def test_entropy_bits():
    assert entropy_bits([0.5, 0.5]) == pytest.approx(1.0)
    assert entropy_bits([0.25] * 4) == pytest.approx(2.0)
    assert entropy_bits([1.0, 0.0]) == 0.0
    assert entropy_bits([]) == 0.0
