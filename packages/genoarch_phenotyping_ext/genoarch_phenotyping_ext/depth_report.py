"""S01-17: abstention by annotation-depth tertile and by annotation source (S01 section 12, Equity).

Median annotations per entry differ between sources (S01 section 12 quotes 12 for OMIM and 22 for Orphanet from the Genoarch data card), so abstention
can fall unevenly. This module counts, over records of finished cases, how often the gate abstained in each depth tertile of the case's gold disease and
in each source, and reports the gap between the thinnest and the best annotated tertile. Depth is the number of annotated terms of the disease entry.

It reports counts and rates only: S01 names no threshold at which a gap becomes a finding, so none is invented here. When every abstention is a
GATE_NOT_CALIBRATED one, the rates are about the missing calibration and the report says so instead of reading them as a pattern.
"""
from __future__ import annotations

import math
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Optional

from . import constants as C

UNCALIBRATED_CODE = "GATE_NOT_CALIBRATED"


@dataclass(frozen=True)
class DepthRecord:
    """One finished case: the gold disease, how many terms its entry has, its source, and what the gate said."""

    case_id: str
    gold_disease: str
    annotation_depth: int
    source: str
    verdict: str
    reason_code: str


def source_of(disease_id: str) -> str:
    """The source prefix of a disease id (`OMIM`, `ORPHA`, `DECIPHER`), or `other`."""
    prefix = disease_id.split(":", 1)[0].upper() if ":" in disease_id else ""
    return prefix if prefix in ("OMIM", "ORPHA", "DECIPHER") else "other"


def annotation_depth(kb: Any, disease_id: str) -> int:
    """Number of annotated terms of a disease in the index (`ann_terms`)."""
    return int(len(kb.ann_terms[kb.disease_index[disease_id]]))


def tertile_cuts(depths: Sequence[int]) -> tuple[int, int]:
    """Two cut points by nearest rank: low is depth <= first cut, mid is <= second cut, high is above. Equal depths always share a tertile."""
    if not depths:
        raise ValueError("no records")
    ordered = sorted(depths)
    n = len(ordered)
    return ordered[math.ceil(n / 3) - 1], ordered[math.ceil(2 * n / 3) - 1]


def tertile_of(depth: int, cuts: tuple[int, int]) -> str:
    return "low" if depth <= cuts[0] else "mid" if depth <= cuts[1] else "high"


def _cell(records: Sequence[DepthRecord]) -> dict[str, Any]:
    n = len(records)
    abstained = [r for r in records if r.verdict == "abstain"]
    reasons = Counter(r.reason_code for r in abstained)
    return {
        "n": n,
        "n_abstain": len(abstained),
        "abstain_rate": None if n == 0 else round(len(abstained) / n, C.OUTPUT_DECIMALS),
        "n_proceed": n - len(abstained),
        "depth_min": min((r.annotation_depth for r in records), default=None),
        "depth_max": max((r.annotation_depth for r in records), default=None),
        "abstain_reasons": dict(sorted(reasons.items())),
    }


def depth_report(records: Sequence[DepthRecord]) -> dict[str, Any]:
    """The report as a plain dict: cut points, one cell per tertile and per source, the tertile by source table, the gap and the notes."""
    if not records:
        raise ValueError("no records")
    cuts = tertile_cuts([r.annotation_depth for r in records])
    by_tertile = {t: [r for r in records if tertile_of(r.annotation_depth, cuts) == t] for t in C.TERTILES}
    sources = sorted({r.source for r in records})
    by_source = {s: [r for r in records if r.source == s] for s in sources}
    cross = {
        t: {s: _cell([r for r in by_tertile[t] if r.source == s]) for s in sources} for t in C.TERTILES
    }
    low, high = _cell(by_tertile["low"]), _cell(by_tertile["high"])
    gap: Optional[float] = None
    if low["abstain_rate"] is not None and high["abstain_rate"] is not None:
        gap = round(low["abstain_rate"] - high["abstain_rate"], C.OUTPUT_DECIMALS)
    abstained = [r for r in records if r.verdict == "abstain"]
    uncalibrated_only = bool(abstained) and all(r.reason_code == UNCALIBRATED_CODE for r in abstained)
    notes = [C.DISPARITY_NOTE]
    if uncalibrated_only:
        notes.append("Every abstention is a missing-calibration one, so these rates are about the missing calibration and not about annotation depth.")
    return {
        "n_records": len(records),
        "tertile_cuts": list(cuts),
        "by_tertile": {t: _cell(by_tertile[t]) for t in C.TERTILES},
        "by_source": {s: _cell(by_source[s]) for s in sources},
        "tertile_by_source": cross,
        "gap_low_minus_high": gap,
        "interpretable": not uncalibrated_only,
        "notes": notes,
    }
