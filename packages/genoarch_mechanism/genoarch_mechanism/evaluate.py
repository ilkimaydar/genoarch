"""The evaluation harness skeleton of S06 section 8 (backlog task 12), on SYNTHETIC cases only.

It holds the metrics and the pass rules of tests E1 to E7 as functions that take results, so that the same code can run on real calibration data later.
Nothing here measures mechanism accuracy: section 8 says the paper reports none. E1 and E4 need Phenopacket Store folds and post-cutoff ClinVar data, which
this package does not have; their functions exist for the harness and are tested on invented numbers only. The pass thresholds are the section 8 "my picks".
"""

from __future__ import annotations

import math
import random
import urllib.parse
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from genoarch_connectors.transports import ReplayTransport
from genoarch_connectors.wire import Request, Response

E1_AUROC_LOWER = 0.55
E2_ECE_MAX = 0.05
E3_FALSE_IMPLAUSIBLE_MAX = 0.065
E4_AUROC_MARGIN = 0.02
FORBIDDEN_HOSTS_COMMERCIAL: tuple[str, ...] = ()
"""Hosts of AlphaGenome and SpliceAI: not read in this work (UNVERIFIED), so the list is empty and the audit works by module name and by the hosts of
the adapters."""


@dataclass(frozen=True)
class Check:
    """One check: the id from section 8, whether it passed and the numbers behind it."""

    id: str
    passed: bool
    detail: str


def auroc(positives: Sequence[float], negatives: Sequence[float]) -> float:
    """Area under the ROC curve by pairs (ties count half). Both lists must be non-empty."""
    if not positives or not negatives:
        raise ValueError("both classes are needed")
    wins = sum(1.0 if p > n else 0.5 if p == n else 0.0 for p in positives for n in negatives)
    return wins / (len(positives) * len(negatives))


def bootstrap_auroc_interval(positives: Sequence[float], negatives: Sequence[float], seed: str, draws: int = 400, level: float = 0.95) -> tuple[float, float]:
    """Percentile interval of the AUROC by resampling each class (a case-level cluster bootstrap would be used on real data; this is the plain version)."""
    rng = random.Random(seed)
    values = sorted(auroc([rng.choice(positives) for _ in positives], [rng.choice(negatives) for _ in negatives]) for _ in range(draws))
    tail = (1 - level) / 2
    return values[int(tail * (draws - 1))], values[int(math.ceil((1 - tail) * (draws - 1)))]


def e1_passes(positives: Sequence[float], negatives: Sequence[float], seed: str = "e1") -> Check:
    """E1: the lower bound of the AUROC interval is above 0.55, else the family is display-only."""
    low, high = bootstrap_auroc_interval(positives, negatives, seed)
    return Check("E1", low > E1_AUROC_LOWER, f"auroc interval {low:.3f} to {high:.3f}, lower bound must exceed {E1_AUROC_LOWER}")


def expected_calibration_error(probabilities: Sequence[float], labels: Sequence[int], bins: int = 10) -> float:
    """Expected calibration error over equal-count bins (the demonstration script's definition)."""
    if len(probabilities) != len(labels) or not probabilities:
        raise ValueError("equal, non-empty lists")
    order = sorted(range(len(probabilities)), key=lambda i: probabilities[i])
    total = 0.0
    for b in range(bins):
        chunk = order[b * len(order) // bins : (b + 1) * len(order) // bins]
        if chunk:
            total += len(chunk) / len(order) * abs(sum(probabilities[i] for i in chunk) / len(chunk) - sum(labels[i] for i in chunk) / len(chunk))
    return total


def e2_passes(probabilities: Sequence[float], labels: Sequence[int]) -> Check:
    """E2: ECE at most 0.05."""
    value = expected_calibration_error(probabilities, labels)
    return Check("E2", value <= E2_ECE_MAX, f"ece {value:.4f}, limit {E2_ECE_MAX}")


def e3_passes(causal_verdicts: Sequence[str]) -> Check:
    """E3: the share of causal genes labelled implausible is at most 0.065 (only strata with n of at least 100 may issue the verdict)."""
    if not causal_verdicts:
        raise ValueError("no verdicts")
    rate = sum(1 for v in causal_verdicts if v == "implausible") / len(causal_verdicts)
    return Check("E3", rate <= E3_FALSE_IMPLAUSIBLE_MAX, f"false-implausible rate {rate:.4f}, limit {E3_FALSE_IMPLAUSIBLE_MAX}")


def e4_passes(auroc_candidate: float, auroc_reference: float) -> Check:
    """E4: the splice component is not worse than a reference predictor by more than 0.02 AUROC."""
    return Check(
        "E4",
        auroc_candidate >= auroc_reference - E4_AUROC_MARGIN,
        f"candidate {auroc_candidate:.3f}, reference {auroc_reference:.3f}, margin {E4_AUROC_MARGIN}",
    )


def e5_passes(run: Callable[[], tuple[str, list[str]]]) -> Check:
    """E5: running twice gives identical verdict digests and identical resource stamps. `run` returns (output digest, stamp lines)."""
    first, second = run(), run()
    return Check("E5", first == second, "identical digest and stamps" if first == second else "the two runs differ")


def e6_passes(run_case: Callable[[int], list[str]], cases: int = 100) -> Check:
    """E6: every synthetic case mapped to a tissue in no dataset yields TISSUE_NOT_COVERED for every gene. `run_case(i)` returns the abstention codes
    of the case."""
    ok = sum(1 for i in range(cases) if (lambda codes: bool(codes) and all(c == "TISSUE_NOT_COVERED" for c in codes))(run_case(i)))
    return Check("E6", ok == cases, f"{ok} of {cases} cases")


class AuditTransport(ReplayTransport):
    """A replay transport that also remembers the host of every request it served, for the E7 audit."""

    def __init__(self, fixtures) -> None:  # type: ignore[no-untyped-def]
        super().__init__(fixtures)
        self.hosts: list[str] = []

    def send(self, request: Request) -> Response:
        """Serve the fixture and record the host."""
        response = super().send(request)
        self.hosts.append(urllib.parse.urlsplit(request.url).netloc)
        return response


def e7_passes(hosts: Sequence[str], modules_called: Sequence[str], blocked: Sequence[str]) -> Check:
    """E7: under the commercial profile no gated module ran and no gated host was called."""
    gated = {"spliceai", "alphagenome"}
    bad = sorted((set(modules_called) & gated) | (set(hosts) & set(FORBIDDEN_HOSTS_COMMERCIAL)))
    missing = sorted(gated - set(blocked))
    return Check("E7", not bad and not missing, f"gated modules or hosts used: {bad}; gated modules not listed as blocked: {missing}")
