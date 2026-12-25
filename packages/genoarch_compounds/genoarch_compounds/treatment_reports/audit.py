"""Extraction audit gate (SB10 AT-11e-2; backlog SB10-08, the gate only).

A field is shown only if the lower Wilson bound of its audited accuracy is at least the minimum (0.90, my pick in SB10). With no audit, or a bound under the
minimum, the field is left blank and the abstention EXTRACTION_NOT_VALIDATED says so. The counts are inputs: this module computes bounds, it does
not label records
(the 200 labelled records and the second labeller are an owner step, SB10-D2) and it measures nothing about real papers.
"""

import math
from typing import Dict, NamedTuple, Optional

from .. import vocab
from .models import ExtractionAudit


def wilson_lower(k: int, n: int, z: float = 1.96) -> float:
    """The lower end of the Wilson score interval for k successes in n trials (z 1.96 for 95 percent)."""
    if n <= 0:
        return 0.0
    if not 0 <= k <= n:
        raise ValueError("k must lie in 0..n")
    p = k / n
    denom = 1 + z * z / n
    centre = p + z * z / (2 * n)
    spread = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (centre - spread) / denom


class FieldGate(NamedTuple):
    """The result of the extraction gate: the lower bound and the pass or fail of each extracted field."""
    lower: Dict[str, float]
    passed: Dict[str, bool]
    n: int
    min_lower_bound: float


def field_gate(audit: Optional[ExtractionAudit]) -> FieldGate:
    """The pass or fail of each extracted field. No audit means every field fails (SB10 section 5: "or no audit exists")."""
    if audit is None:
        return FieldGate({f: 0.0 for f in vocab.EXTRACTED_FIELDS}, {f: False for f in vocab.EXTRACTED_FIELDS}, 0, vocab.MIN_LOWER_BOUND)
    lower = {f: (wilson_lower(audit.k[f], audit.n) if f in audit.k else 0.0) for f in vocab.EXTRACTED_FIELDS}
    return FieldGate(lower, {f: lower[f] >= audit.min_lower_bound for f in vocab.EXTRACTED_FIELDS}, audit.n, audit.min_lower_bound)
