"""S03 section 4.2 and 5: the allele-number-aware frequency rule and the per-stratum conformal risk control.

For each ancestry group with counts (AC, AN) the one-sided exact Clopper-Pearson 95% bounds lb and ub are compared with a threshold T. The states
COMMON, RARE_RESOLVED, UNRESOLVED_ANCESTRY and UNRESOLVED_SPARSE are tested in that order (S03 section 4.2). Absence of a variant from a group with too few
alleles is never evidence of rarity: that is the point of the rule.

No third-party numerics: the bounds use an incomplete-beta function written here from the continued fraction of DLMF 8.17.22 (that page was not read in
this session: UNVERIFIED as a source). The code is checked in the tests against exact binomial sums, closed forms and the numbers quoted in the spec.
Written fresh from the specification; `S03_examples/frequency_rule.py` was read for the expected values only.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from .codes import COMMON, RARE_RESOLVED, UNRESOLVED_ANCESTRY, UNRESOLVED_SPARSE

ALPHA = 0.05  # S03 section 2, params.alpha
REMOVAL_GROUPS: Tuple[str, ...] = ("afr", "amr", "eas", "nfe", "sas")  # S03 section 4.2
UNKNOWN_REQUIRED: Tuple[str, ...] = ("afr", "amr", "eas", "mid", "nfe", "sas")  # S03 section 4.2, "my pick"
W_MIN = 0.2  # S03 section 4.2: a patient group with weight at least this is required ("my pick")
MIN_CAL_N = 100  # S03 section 5: strata with fewer calibration cases get lambda = 1 and guarantee none ("my pick")
DEFAULT_LAMBDA_GRID: Tuple[float, ...] = (0.1, 0.2, 0.5, 1.0, 2.0, 5.0, 10.0)  # S03 section 5 gives the range 0.1 to 10 only: the steps are UNVERIFIED

# S03 section 4.2: Exomiser's documented maxima, as read by the spec.
DEFAULT_T: Dict[str, float] = {"ad": 1e-3, "ar_hom": 1e-3, "x": 1e-3, "comp_het": 2e-2, "mt": 2e-3}


class FrequencyInputError(ValueError):
    """Counts or thresholds outside their domain."""


# --- incomplete beta and exact binomial bounds --------------------------------------------------------------------------------
_TINY = 1e-300


def _beta_cf(a: float, b: float, x: float) -> float:
    """Continued fraction of the regularised incomplete beta (modified Lentz), good where x < (a + 1) / (a + b + 2)."""
    f = _TINY
    c = f
    d = 0.0
    for j in range(1, 100001):
        if j == 1:
            coefficient = 1.0
        else:
            k = j - 1  # the d_k of DLMF 8.17.22
            m = k // 2
            if k % 2 == 1:
                coefficient = -((a + m) * (a + b + m) * x) / ((a + 2 * m) * (a + 2 * m + 1))
            else:
                coefficient = (m * (b - m) * x) / ((a + 2 * m - 1) * (a + 2 * m))
        d = 1.0 + coefficient * d
        if abs(d) < _TINY:
            d = _TINY
        c = 1.0 + coefficient / c
        if abs(c) < _TINY:
            c = _TINY
        d = 1.0 / d
        delta = c * d
        f *= delta
        if abs(delta - 1.0) < 1e-15:
            return f
    raise ArithmeticError("incomplete beta continued fraction did not converge")


def beta_cdf(x: float, a: float, b: float) -> float:
    """Regularised incomplete beta function I_x(a, b) for a, b > 0 and 0 <= x <= 1."""
    if not (a > 0 and b > 0):
        raise FrequencyInputError("beta parameters must be positive")
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    log_front = a * math.log(x) + b * math.log1p(-x) - (math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b))
    if x < (a + 1.0) / (a + b + 2.0):
        return math.exp(log_front) * _beta_cf(a, b, x) / a
    return 1.0 - math.exp(log_front) * _beta_cf(b, a, 1.0 - x) / b


def beta_ppf(q: float, a: float, b: float) -> float:
    """The x with I_x(a, b) = q, by bisection to a relative width of 1e-13."""
    if not 0.0 < q < 1.0:
        raise FrequencyInputError("quantile must lie in (0, 1)")
    lo, hi = 0.0, 1.0
    for _ in range(300):
        mid = 0.5 * (lo + hi)
        if beta_cdf(mid, a, b) < q:
            lo = mid
        else:
            hi = mid
        if hi - lo <= 1e-13 * hi:
            break
    return 0.5 * (lo + hi)


def _check_counts(ac: Any, an: Any) -> None:
    for name, value in (("ac", ac), ("an", an)):
        if isinstance(value, bool) or not isinstance(value, int):
            raise FrequencyInputError("%s must be an integer" % name)
        if value < 0:
            raise FrequencyInputError("%s must not be negative" % name)
    if ac > an:
        raise FrequencyInputError("ac must not exceed an")


@lru_cache(maxsize=4096)
def upper_bound(ac: int, an: int, alpha: float = ALPHA) -> float:
    """One-sided exact (Clopper-Pearson) upper confidence bound on an allele frequency. No alleles observed in no samples gives 1.0."""
    _check_counts(ac, an)
    if an == 0 or ac >= an:
        return 1.0
    if ac == 0:
        return -math.expm1(math.log(alpha) / an)  # closed form: 1 - alpha ** (1 / an)
    return beta_ppf(1.0 - alpha, ac + 1, an - ac)


@lru_cache(maxsize=4096)
def lower_bound(ac: int, an: int, alpha: float = ALPHA) -> float:
    """One-sided exact (Clopper-Pearson) lower confidence bound on an allele frequency."""
    _check_counts(ac, an)
    if an == 0 or ac == 0:
        return 0.0
    if ac == an:
        return math.exp(math.log(alpha) / an)
    return beta_ppf(alpha, ac, an - ac + 1)


def an_required(threshold: float, alpha: float = ALPHA) -> int:
    """Smallest allele number at which zero observed alleles gives an upper bound at or below `threshold` (S03 section 4.2, close to 3 / T)."""
    if not 0.0 < threshold < 1.0:
        raise FrequencyInputError("T must lie in (0, 1)")
    return math.ceil(math.log(alpha) / math.log1p(-threshold))


def controls_needed(an: int, required: int) -> int:
    """Unrelated same-ancestry individuals to add so the group reaches the required allele number (two alleles each; S03 section 5, 22,461 in the example)."""
    return max(0, math.ceil((required - an) / 2))


def max_credible_af(prevalence: float, allelic_contribution: float, penetrance: float) -> float:
    """Maximum credible allele frequency for a dominant disease: prevalence x allelic contribution / (2 x penetrance) (S03 section 4.2, Whiffin
    2017 as read there)."""
    for name, value in (("prevalence", prevalence), ("allelic_contribution", allelic_contribution), ("penetrance", penetrance)):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0.0 < value <= 1.0:
            raise FrequencyInputError("%s must lie in (0, 1]" % name)
    return prevalence * allelic_contribution / (2.0 * penetrance)


def round_sig(value: float, digits: int = 4) -> float:
    """Round to `digits` significant figures (the rounding rule of every printed bound; 0.0 stays 0.0)."""
    if value == 0.0:
        return 0.0
    return float("%.*g" % (digits, value))


# --- the rule ---------------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class FreqResult:
    """One variant's frequency evidence: the state, the threshold used, and the per-group counts and bounds."""

    state: str
    threshold: float
    an_required: int
    groups: Dict[str, Dict[str, Any]]
    required: Tuple[str, ...]
    alleles_short: Dict[str, int]
    common_groups: Tuple[str, ...] = ()
    lambda_scale: float = 1.0
    alpha: float = ALPHA
    extra: Dict[str, Any] = field(default_factory=dict)

    def to_contract(self, digits: int = 4) -> Dict[str, Any]:
        """The `freq` block of S03Output with bounds rounded to `digits` significant figures."""
        groups = {
            name: {"ac": row["ac"], "an": row["an"], "lb95": round_sig(row["lb95"], digits), "ub95": round_sig(row["ub95"], digits)}
            for name, row in sorted(self.groups.items())
        }
        return {"groups": groups, "T": round_sig(self.threshold, digits), "an_required": self.an_required, "state": self.state}


def classify(
    counts: Mapping[str, Tuple[int, int]],
    patient_weights: Optional[Mapping[str, float]],
    threshold: float,
    *,
    alpha: float = ALPHA,
    lambda_scale: float = 1.0,
    removal_groups: Sequence[str] = REMOVAL_GROUPS,
    unknown_required: Sequence[str] = UNKNOWN_REQUIRED,
    w_min: float = W_MIN,
) -> FreqResult:
    """Apply S03 section 4.2 to one variant.

    `counts` maps an ancestry group to (AC, AN); `patient_weights` maps the patient's declared groups to weights, or is None when ancestry is unknown.
    A required group with no counts is treated as AN = 0, so it can never certify rarity. `lambda_scale` scales T for the COMMON test only (the
    calibrated T_eff = lambda x T of section 5); RARE_RESOLVED always uses the unscaled T.
    """
    if not 0.0 < threshold < 1.0:
        raise FrequencyInputError("T must lie in (0, 1)")
    if not lambda_scale > 0.0:
        raise FrequencyInputError("lambda_scale must be positive")
    declared = {name for name, weight in (patient_weights or {}).items() if weight >= w_min}
    required = declared or set(unknown_required)
    eligible = set(removal_groups) | declared
    needed = an_required(threshold, alpha)
    detail: Dict[str, Dict[str, Any]] = {}
    for name, (ac, an) in counts.items():
        detail[name] = {"ac": ac, "an": an, "lb95": lower_bound(ac, an, alpha), "ub95": upper_bound(ac, an, alpha)}
    for name in required:
        detail.setdefault(name, {"ac": 0, "an": 0, "lb95": 0.0, "ub95": 1.0})
    common = tuple(sorted(name for name in eligible if name in detail and detail[name]["lb95"] > lambda_scale * threshold))
    if common:
        state = COMMON
    elif all(detail[name]["ub95"] <= threshold for name in required):
        state = RARE_RESOLVED
    elif any(detail[name]["an"] < needed for name in required):
        state = UNRESOLVED_ANCESTRY
    else:
        state = UNRESOLVED_SPARSE
    short = {name: max(0, needed - detail[name]["an"]) for name in sorted(required)}
    return FreqResult(
        state=state,
        threshold=threshold,
        an_required=needed,
        groups=detail,
        required=tuple(sorted(required)),
        alleles_short=short,
        common_groups=common,
        lambda_scale=lambda_scale,
        alpha=alpha,
    )


def choose_threshold(
    chrom: str,
    gene: Optional[str],
    candidate_comp_het: bool,
    priors: Optional[Iterable[Mapping[str, Any]]] = None,
) -> Tuple[float, str]:
    """The threshold T for one variant and the basis it came from.

    Order: a dominant prior on the gene with prevalence, allelic contribution and penetrance (maximum credible AF); chrM; a candidate compound-heterozygous
    gene (two or more variants carried by the proband); otherwise the default for AD, AR homozygous and X-linked. The order is this package's reading of
    S03 section 4.2 (the spec gives the values, not the precedence): UNVERIFIED. A recessive prior has no formula in the spec and is not used.
    """
    for prior in priors or ():
        if gene and prior.get("gene") == gene and str(prior.get("moi", "")).upper() == "AD":
            keys = ("prevalence", "allelic_contribution", "penetrance")
            if all(prior.get(key) is not None for key in keys):
                return max_credible_af(prior["prevalence"], prior["allelic_contribution"], prior["penetrance"]), "prior_max_credible_af"
    if chrom == "MT":
        return DEFAULT_T["mt"], "default_mt"
    if candidate_comp_het:
        return DEFAULT_T["comp_het"], "default_comp_het"
    return DEFAULT_T["ad"], "default_ad_ar_hom_x"


# --- conformal risk control per stratum (S03 section 5) ----------------------------------------------------------------------
def crc_max_misses(n: int, alpha: float = ALPHA, bound: float = 1.0) -> Optional[int]:
    """Largest number of calibration misses k (0/1 loss) with (k + B) / (n + 1) <= alpha; None when no k qualifies (n < 19 at alpha 0.05)."""
    k = math.floor(alpha * (n + 1) - bound + 1e-9)
    return k if k >= 0 else None


def crc_lambda_hat(lb95_of_causal: Sequence[float], threshold: float, lambdas: Sequence[float] = DEFAULT_LAMBDA_GRID, alpha: float = ALPHA) -> Optional[float]:
    """Smallest grid lambda with n / (n + 1) x R_n(lambda) + 1 / (n + 1) <= alpha, or None (guarantee none, use lambda = 1).

    A calibration case is a miss at lambda when the causal variant's lower bound exceeds lambda x T (S03 section 5; Angelopoulos et al., arXiv 2208.02814,
    Theorem 1, as quoted there: the paper was not read in this session).
    """
    n = len(lb95_of_causal)
    if n == 0:
        return None
    for lam in sorted(lambdas):
        risk = sum(1 for value in lb95_of_causal if value > lam * threshold) / n
        if n / (n + 1) * risk + 1 / (n + 1) <= alpha:
            return lam
    return None


def calibrate_stratum(
    stratum: str, lb95_of_causal: Sequence[float], threshold: float, *, alpha: float = ALPHA, lambdas: Sequence[float] = DEFAULT_LAMBDA_GRID
) -> Dict[str, Any]:
    """The risk-ledger row of one stratum. Fewer than MIN_CAL_N cases (or no finite lambda) gives lambda 1 and guarantee none."""
    n = len(lb95_of_causal)
    lam = crc_lambda_hat(lb95_of_causal, threshold, lambdas, alpha) if n >= MIN_CAL_N else None
    return {
        "stage": "S03",
        "guarantee": "stratum" if lam is not None else "none",
        "stratum": stratum,
        "n_cal": n,
        "lambda_hat": lam,
        "alpha_spent": alpha if lam is not None else None,
    }


def state_counts(results: Iterable[FreqResult]) -> Dict[str, int]:
    """How many variants fell in each state (every state key present, zeros included)."""
    counts: List[str] = [result.state for result in results]
    return {state: counts.count(state) for state in (COMMON, RARE_RESOLVED, UNRESOLVED_ANCESTRY, UNRESOLVED_SPARSE)}
