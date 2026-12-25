"""Step 8e: cohort-level discovery with multiplicity control (SB7 section 4 8e, tasks SB7-08 and the native part of SB7-09).

numpy and the standard library only.

The test is the per-gene Poisson upper tail of qualifying de novo counts against a pinned expected-rate table (the model family SB7 cites as [SA14] and
[WA15]; those papers were not read here). One multiplicity step runs over the declared gene list, a neutral-variant ratio guards the controls, and
the module abstains when the cohort is small or the controls disagree. Nothing is calibrated: a p-value here is a model tail probability.

Not built (SB7-09, LICENCE): importers for RaMeDiES, TRAPD, SAIGE-GENE+ and REGENIE tables.

Rounding rule for outputs: `expected` to 6 decimals, `p` and `p_adj` to 6 significant digits; ratios to 6 decimals.
"""

from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from .common import CELL_FLOOR, RoutingError, envelope, make_abstention, seal

FAMILIES = ("trio", "duo", "singleton")
LINKAGE = ("yes", "no", "unknown")
CORRECTIONS = ("bonferroni", "bh")
RECURRENCE_LABEL = "Descriptive only. No test was run."
# The shape of `contract.GENE_SYMBOL_PATTERN`; a test holds the two equal (this module stays numpy and stdlib only).
_GENE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,30}$")


def _sig(value: float, digits: int = 6) -> float:
    return float(f"{value:.{digits}g}")


def poisson_sf(k: int, lam: float) -> float:
    """P(X >= k) for X Poisson(lam), by direct summation in log space (no scipy). `k` is a non-negative integer, `lam` is positive.

    Above the mean the upper tail is summed directly (accurate for tiny tails such as 1e-7); at or below the mean the lower tail is summed and
    subtracted from one, which is safe there because the lower tail is at most about one half.
    """
    if isinstance(k, bool) or not isinstance(k, int) or k < 0:
        raise RoutingError("the count k must be a non-negative integer")
    if not (isinstance(lam, (int, float)) and math.isfinite(lam) and lam > 0):
        raise RoutingError("the expected count must be a positive finite number")
    if k == 0:
        return 1.0
    spread = 200 + int(20 * math.sqrt(lam))
    top = k + spread
    logs = np.log(np.arange(1, top + 1, dtype=float))
    log_fact = np.concatenate(([0.0], np.cumsum(logs)))  # log(i!) for i = 0..top
    index = np.arange(0, top + 1, dtype=float)
    log_pmf = -lam + index * math.log(lam) - log_fact
    if k > lam:
        return float(min(1.0, math.exp(float(np.logaddexp.reduce(log_pmf[k:])))))
    lower = math.exp(float(np.logaddexp.reduce(log_pmf[:k])))
    return float(max(0.0, min(1.0, 1.0 - lower)))


def bonferroni_adjust(p_values: Sequence[float], m: int) -> List[float]:
    """Bonferroni over `m` declared tests: min(1, p * m). The declared number, not the number of genes with a hit (check E3)."""
    if m < len(p_values) or m < 1:
        raise RoutingError("the declared number of tested genes is smaller than the number of genes tested")
    return [min(1.0, float(p) * m) for p in p_values]


def bh_adjust(p_values: Sequence[float], m: Optional[int] = None) -> List[float]:
    """Benjamini-Hochberg adjusted p-values over `m` declared tests (default: the number given). Missing tests count as p = 1.

    Adjusted value of the test with rank j is the smallest of p_(i) * m / i over ranks i >= j, capped at 1; results come back in the input order.
    """
    n = len(p_values)
    if n == 0:
        return []
    total = n if m is None else m
    if total < n or total < 1:
        raise RoutingError("the declared number of tested genes is smaller than the number of genes tested")
    p = np.asarray(p_values, dtype=float)
    order = np.argsort(p, kind="stable")
    ranked = p[order] * total / np.arange(1, n + 1, dtype=float)
    # The step-up value is never below the raw p-value in exact arithmetic; the maximum keeps that true when the product rounds down by one unit.
    adjusted_sorted = np.minimum(1.0, np.maximum(np.minimum.accumulate(ranked[::-1])[::-1], p[order]))
    out = np.empty(n, dtype=float)
    out[order] = adjusted_sorted
    return [float(x) for x in out]


def suppress(count: int) -> Any:
    """A count for the counts-only summary: 1 to 4 print as "<5" (SB7-D5 default, an IMP29 reading of "my pick"); 0 and 5 or more print as numbers."""
    return count if (count == 0 or count >= CELL_FLOOR) else "<" + str(CELL_FLOOR)


def neutral_ratio_ok(observed: float, expected: float, bounds: Sequence[float]) -> Tuple[bool, float]:
    """The neutral-variant check (the synonymous device of [GU18], SB7 section 4 8e): the ratio and whether it lies inside the bounds (inclusive)."""
    if not (expected > 0 and len(bounds) == 2 and bounds[0] < bounds[1]):
        raise RoutingError("neutral-variant expectation and bounds are not usable")
    ratio = float(observed) / float(expected)
    return bounds[0] <= ratio <= bounds[1], ratio


def _validate(inp: Mapping[str, Any]) -> None:
    params = inp.get("params")
    if not isinstance(params, Mapping) or not isinstance(inp.get("cases"), list) or not isinstance(inp.get("expected_per_family"), Mapping):
        raise RoutingError("cohort input needs cases, expected_per_family and params")
    for name in ("tested_genes", "correction", "alpha", "min_families", "syn_observed", "syn_expected", "syn_ratio_bounds"):
        if name not in params:
            raise RoutingError("params is missing " + name)
    if params["correction"] not in CORRECTIONS:
        raise RoutingError("correction is not bonferroni or bh")
    if not (0 < params["alpha"] < 1):
        raise RoutingError("alpha must lie between 0 and 1")
    if not (
        isinstance(params["tested_genes"], int) and params["tested_genes"] >= 1 and isinstance(params["min_families"], int) and params["min_families"] >= 1
    ):
        raise RoutingError("tested_genes and min_families must be positive integers")
    for case in inp["cases"]:
        if case.get("family") not in FAMILIES or case.get("data_linkage") not in LINKAGE:
            raise RoutingError("a case has a family type or a data_linkage value outside the closed lists")
        for hit in case.get("qualifying", []):
            if not isinstance(hit.get("gene_symbol"), str) or not _GENE.fullmatch(hit["gene_symbol"]):
                raise RoutingError("a qualifying hit has no gene symbol of the plain symbol shape")
    for gene, rate in inp["expected_per_family"].items():
        if not (isinstance(rate, (int, float)) and rate > 0):
            raise RoutingError("an expected rate must be a positive number")


def _counts(included: Sequence[Mapping[str, Any]]) -> Tuple[Dict[str, int], Dict[str, int]]:
    observed: Dict[str, int] = {}
    families: Dict[str, int] = {}
    for case in included:
        seen = set()
        for hit in case.get("qualifying", []):
            gene = hit["gene_symbol"]
            observed[gene] = observed.get(gene, 0) + 1
            seen.add(gene)
        for gene in seen:
            families[gene] = families.get(gene, 0) + 1
    return observed, families


def run_cohort(inp: Mapping[str, Any], *, pins: Sequence[Mapping[str, Any]] = (), knowledge_asof: Optional[str] = None) -> Dict[str, Any]:
    """Run the 8e test. Returns a sealed output (ANSWERED, or ABSTAINED with `cohort_too_small` or `control_mismatch`). No case id leaves in an export.

    Families whose `data_linkage` is not "yes" are left out and counted. Under `min_families` included families the module abstains and shows only a
    descriptive recurrence list (genes seen in two or more families) with no p-values. A gene absent from the rate table is skipped and listed.
    """
    _validate(inp)
    params = inp["params"]
    included = [case for case in inp["cases"] if case["data_linkage"] == "yes"]
    excluded = len(inp["cases"]) - len(included)
    observed, families = _counts(included)
    cohort = {"families_in": len(included), "excluded": {"no_linkage": excluded}, "syn_ratio": None}
    if len(included) < params["min_families"]:
        recurrence = [{"gene_symbol": g, "families": n} for g, n in sorted(families.items(), key=lambda item: (-item[1], item[0])) if n >= 2]
        abstention = make_abstention(
            "cohort_too_small", {"families": len(included), "min_families": params["min_families"]}, n=len(included), min=params["min_families"]
        )
        out = envelope(
            "ABSTAINED",
            abstention=abstention,
            pins=pins,
            knowledge_asof=knowledge_asof,
            cohort=cohort,
            genes=[],
            recurrence=recurrence,
            recurrence_label=RECURRENCE_LABEL,
            summary_export=[],
            handoff_8a=[],
        )
        return seal(out)
    ok, ratio = neutral_ratio_ok(params["syn_observed"], params["syn_expected"], params["syn_ratio_bounds"])
    cohort["syn_ratio"] = _sig(ratio, 6)
    if not ok:
        abstention = make_abstention("control_mismatch", {"syn_ratio": round(ratio, 6)}, r=format(ratio, ".3f"))
        out = envelope(
            "ABSTAINED",
            abstention=abstention,
            pins=pins,
            knowledge_asof=knowledge_asof,
            cohort=cohort,
            genes=[],
            recurrence=[],
            summary_export=[],
            handoff_8a=[],
        )
        return seal(out)
    rates = inp["expected_per_family"]
    skipped = sorted(g for g in observed if g not in rates)
    tested = sorted(g for g in observed if g in rates)
    n_families = len(included)
    expected = {g: n_families * float(rates[g]) for g in tested}
    p_values = [poisson_sf(observed[g], expected[g]) for g in tested]
    m = params["tested_genes"]
    if m < len(tested):
        raise RoutingError("the declared number of tested genes is smaller than the number of genes with a hit")
    adjusted = bonferroni_adjust(p_values, m) if params["correction"] == "bonferroni" else bh_adjust(p_values, m)
    rows = []
    for gene, p, p_adj in zip(tested, p_values, adjusted):
        rows.append(
            {
                "gene_symbol": gene,
                "test": "dn_poisson",
                "observed": observed[gene],
                "expected": round(expected[gene], 6),
                "p": _sig(p),
                "p_adj": _sig(p_adj),
                "families": families[gene],
                "significant": bool(p_adj < params["alpha"]),
            }
        )
    rows.sort(key=lambda row: (row["p"], row["gene_symbol"]))
    summary = [{"gene_symbol": r["gene_symbol"], "families": suppress(r["families"]), "significant": r["significant"]} for r in rows]
    handoff = sorted(r["gene_symbol"] for r in rows if r["significant"])
    multiplicity = {"correction": params["correction"], "tested_genes": m, "alpha": params["alpha"]}
    out = envelope(
        "ANSWERED",
        pins=pins,
        knowledge_asof=knowledge_asof,
        cohort=cohort,
        genes=rows,
        recurrence=[],
        summary_export=summary,
        handoff_8a=handoff,
        multiplicity=multiplicity,
        skipped_genes=skipped,
    )
    return seal(out)
