"""A small evaluation harness for 4b on SYNTHETIC labelled cases (SB4 section 8, 4b; the skeleton of task SB4-05).

SB4 asks for the share of benign variants that receive BP4 and of pathogenic variants that receive PP3, with Wilson 95% intervals, beside the lane table
(the metric of UDL-02647 as the specification quotes it). The truth set of the specification (ClinVar two-star P/LP against B/LB variants from a dated
archive) is NOT built: it needs a download, so this harness takes labelled cases from the caller. Whatever it prints is exploratory and labelled so; the
labels in the tests are invented. It calls the same `score_variants` the platform calls.
"""

from __future__ import annotations

from math import sqrt
from typing import Any, Dict, Optional, Sequence, Tuple

from .shims import S03Variant
from .splice import ScoreRow, score_variants

Z95 = 1.959964  # the two-sided 95% point of the normal distribution


def wilson_interval(successes: int, n: int, z: float = Z95) -> Optional[Tuple[float, float]]:
    """The Wilson score interval for a proportion, or None when n is 0."""
    if n <= 0 or successes < 0 or successes > n:
        return None
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    # At 0 successes the lower end is exactly 0 and at n successes the upper end is exactly 1; floating-point drift is not allowed to leak out of that.
    return (0.0 if successes == 0 else max(0.0, centre - half), 1.0 if successes == n else min(1.0, centre + half))


def _share(k: int, n: int) -> Dict[str, Any]:
    ci = wilson_interval(k, n)
    return {"n": n, "k": k, "share": None if n == 0 else k / n, "wilson95": None if ci is None else [ci[0], ci[1]]}


def evaluate_splice(
    labelled: Sequence[Tuple[S03Variant, str]],
    rows: Sequence[ScoreRow],
    *,
    licence_mode: str,
    operator_profile: str = "non_commercial_org",
    label: str = "SYNTHETIC cases; exploratory, not a validation",
) -> Dict[str, Any]:
    """Score labelled variants (`pathogenic` or `benign`) and report PP3 among the pathogenic ones and BP4 among the benign ones, with Wilson intervals,
    the number of variants that abstained and the lane table. A variant that abstained counts in the denominator, never as a success."""
    out = score_variants([v for v, _ in labelled], rows, licence_mode=licence_mode, operator_profile=operator_profile)
    path_n = path_k = ben_n = ben_k = abstained = 0
    for (variant, truth), result in zip(labelled, out["variants"]):
        codes = {e["code"] for e in result["evidence"]}
        abstained += 1 if result["abstentions"] else 0
        if truth == "pathogenic":
            path_n += 1
            path_k += 1 if "PP3" in codes else 0
        elif truth == "benign":
            ben_n += 1
            ben_k += 1 if "BP4" in codes else 0
        else:
            raise ValueError("a label is `pathogenic` or `benign`")
    return {
        "label": label,
        "pathogenic_given_pp3": _share(path_k, path_n),
        "benign_given_bp4": _share(ben_k, ben_n),
        "abstained": abstained,
        "lane_table": out["lane_table"],
    }
