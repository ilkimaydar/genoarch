"""Statistics for the S07 likelihood-ratio rules, written with the standard library and numpy only (no scipy).

S07 section 4 and its worked example need five things: the negative-binomial and binomial distribution functions (model power of the expression
and allelic lanes), one-sided exact (Clopper-Pearson) bounds on a proportion (section 5, "one-sided 90%"), and the entropy of a posterior in bits
(expected information gain, section 5). Everything here is deterministic and offline.

The distribution functions are written through the regularised incomplete beta function `I_x(a, b)`, evaluated with the continued fraction of
Lentz's method. The tests compare them with exact sums of the probability mass function and with the numbers that the S07 section 4 and 5
printed from scipy (power table, five lower bounds, the worked-example p-values and powers). The negative binomial uses the S07 worked example's
parametrisation: variance = mu + phi * mu^2, so the size is n = 1 / phi and the success probability is n / (n + mu).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable

import numpy as np

_TINY = 1e-300
_EPS = 3e-16
_MAX_ITER = 1000


def _log_beta(a: float, b: float) -> float:
    return math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)


def _beta_continued_fraction(a: float, b: float, x: float) -> float:
    """The continued fraction of the incomplete beta function (modified Lentz), valid for x < (a + 1) / (a + b + 2)."""
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > _TINY else _TINY)
    h = d
    for m in range(1, _MAX_ITER + 1):
        m2 = 2 * m
        term = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + term * d
        d = 1.0 / (d if abs(d) > _TINY else _TINY)
        c = 1.0 + term / c
        c = c if abs(c) > _TINY else _TINY
        h *= d * c
        term = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + term * d
        d = 1.0 / (d if abs(d) > _TINY else _TINY)
        c = 1.0 + term / c
        c = c if abs(c) > _TINY else _TINY
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < _EPS:
            return h
    raise ArithmeticError("incomplete beta continued fraction did not converge")  # pragma: no cover - not reached for the parameter ranges used


def betainc(a: float, b: float, x: float) -> float:
    """The regularised incomplete beta function I_x(a, b) for a > 0, b > 0 and 0 <= x <= 1."""
    if not (a > 0.0 and b > 0.0):
        raise ValueError("betainc needs a > 0 and b > 0")
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    front = math.exp(a * math.log(x) + b * math.log1p(-x) - _log_beta(a, b))
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _beta_continued_fraction(a, b, x) / a
    return 1.0 - front * _beta_continued_fraction(b, a, 1.0 - x) / b


def betaincinv(p: float, a: float, b: float) -> float:
    """The x with I_x(a, b) = p, found by bisection (the function is increasing in x); 100 halvings give full double precision."""
    if not 0.0 <= p <= 1.0:
        raise ValueError("p must lie in [0, 1]")
    if p == 0.0:
        return 0.0
    if p == 1.0:
        return 1.0
    low, high = 0.0, 1.0
    for _ in range(100):
        mid = (low + high) / 2.0
        if betainc(a, b, mid) < p:
            low = mid
        else:
            high = mid
    return (low + high) / 2.0


def nb_cdf(k: int, mu: float, phi: float) -> float:
    """P(X <= k) for a negative binomial with mean mu and variance mu + phi * mu^2 (the S07 worked-example parametrisation)."""
    if mu < 0.0 or phi <= 0.0:
        raise ValueError("nb_cdf needs mu >= 0 and phi > 0")
    if k < 0:
        return 0.0
    if mu == 0.0:
        return 1.0
    size = 1.0 / phi
    return betainc(size, k + 1.0, size / (size + mu))


def binom_cdf(k: int, n: int, p: float) -> float:
    """P(X <= k) for X ~ Binomial(n, p)."""
    if n < 0 or not 0.0 <= p <= 1.0:
        raise ValueError("binom_cdf needs n >= 0 and 0 <= p <= 1")
    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    if p == 0.0:
        return 1.0
    if p == 1.0:
        return 0.0
    return betainc(n - k, k + 1.0, 1.0 - p)


def _largest_count_at_most(cdf: Callable[[int], float], alpha: float, upper: int | None) -> int:
    """The largest count c with cdf(c) <= alpha, or -1 when cdf(0) already exceeds alpha. The cdf must be non-decreasing."""
    if cdf(0) > alpha:
        return -1
    low, high = 0, 1
    while cdf(high) <= alpha:
        low, high = high, high * 2
        if upper is not None and low >= upper:
            return upper
    while high - low > 1:
        mid = (low + high) // 2
        if cdf(mid) <= alpha:
            low = mid
        else:
            high = mid
    return low


def nb_critical_lower(mu: float, phi: float, alpha: float) -> int:
    """The largest count c with P(X <= c | mean mu) <= alpha: the lower-tail rejection region of the expression test (-1 when empty)."""
    return _largest_count_at_most(lambda c: nb_cdf(c, mu, phi), alpha, None)


def nb_power_lower(mu: float, fold_change: float, phi: float, alpha: float) -> tuple[int, float]:
    """Model power of the lower-tail negative-binomial test at level alpha for a true mean of fold_change * mu; returns (critical count, power)."""
    crit = nb_critical_lower(mu, phi, alpha)
    if crit < 0:
        return crit, 0.0
    return crit, nb_cdf(crit, mu * fold_change, phi)


def binom_critical_lower(n: int, alpha: float, p0: float = 0.5) -> int:
    """The largest count c with P(X <= c | n, p0) <= alpha (-1 when empty): the lower-tail rejection region of the allelic test."""
    return _largest_count_at_most(lambda c: binom_cdf(c, n, p0), alpha, n)


def binom_power_lower(n: int, p_alt: float, alpha: float, p0: float = 0.5) -> tuple[int, float]:
    """Model power of the one-sided binomial allelic test against p0 when the true alternative-allele fraction is p_alt."""
    crit = binom_critical_lower(n, alpha, p0)
    if crit < 0:
        return crit, 0.0
    return crit, binom_cdf(crit, n, p_alt)


def cp_lower(successes: int, n: int, confidence: float = 0.90) -> float:
    """One-sided exact (Clopper-Pearson) lower confidence bound on a proportion. Zero successes give 0."""
    if not 0 <= successes <= n or n <= 0:
        raise ValueError("cp_lower needs 0 <= successes <= n and n > 0")
    if successes == 0:
        return 0.0
    return betaincinv(1.0 - confidence, float(successes), float(n - successes + 1))


def cp_upper(successes: int, n: int, confidence: float = 0.90) -> float:
    """One-sided exact (Clopper-Pearson) upper confidence bound on a proportion. All successes give 1."""
    if not 0 <= successes <= n or n <= 0:
        raise ValueError("cp_upper needs 0 <= successes <= n and n > 0")
    if successes == n:
        return 1.0
    return betaincinv(confidence, float(successes + 1), float(n - successes))


def entropy_bits(probabilities: Iterable[float]) -> float:
    """Shannon entropy in bits of a probability vector (zeros contribute nothing); the vector is not renormalised."""
    values = np.asarray(list(probabilities), dtype=float)
    positive = values[values > 0.0]
    return float(-(positive * np.log2(positive)).sum())
