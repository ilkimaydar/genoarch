"""SB12-09 leftovers (AT-15B): reconciliation with aggregate counts and the 20-row transcription sample.

SB12 section 8.2 asks a trial methodologist to compare 20 random rows with the registry pages and to explain each difference between the per-trial
totals and the aggregate-mode totals. Both are people's work. This module prepares them: ``reconcile`` compares the counts and says which
differences nobody has explained yet (reported, not gated, as the spec says until a first run shows whether the two modes count the same fields),
and ``transcription_sample`` picks the rows by a hash of a seed text, so the same block and seed give the same rows. The worksheet is a draft; it
is sent to no one.
"""

from __future__ import annotations

import hashlib
from typing import Dict, List, Literal, Mapping, Optional, Sequence

from genoarch_translation.models import EndpointRow, S15bOutput

from .base import Ext

ROLES = ("primary", "secondary", "other")
SAMPLE_SIZE = 20  # SB12 section 8.2
COLUMNS = ("item_key", "nct_id", "role", "measure_text", "time_frame_text", "page_text_matches", "difference_noted")
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


class Reconciliation(Ext):
    per_trial: Dict[str, int]
    aggregate: Dict[str, int]
    differences: Dict[str, int]
    explained: Dict[str, str]
    unexplained: List[str]
    gated: Literal[False] = False


class SampleRow(Ext):
    item_key: str
    nct_id: str
    role: str
    measure_text: str
    time_frame_text: str


def role_counts(rows: Sequence[EndpointRow]) -> Dict[str, int]:
    return {role: sum(1 for r in rows if r.role == role) for role in ROLES}


def reconcile(block: S15bOutput, aggregate: Mapping[str, int], explanations: Optional[Mapping[str, str]] = None) -> Reconciliation:
    """Per-trial row counts by role against aggregate-mode counts. A role that differs and has no explanation is listed as unexplained."""
    explanations = explanations or {}
    mine = role_counts(block.rows)
    other = {role: int(aggregate.get(role, 0)) for role in ROLES}
    diff = {role: mine[role] - other[role] for role in ROLES}
    return Reconciliation(
        per_trial=mine,
        aggregate=other,
        differences=diff,
        explained={r: explanations[r] for r in ROLES if diff[r] and r in explanations},
        unexplained=[r for r in ROLES if diff[r] and r not in explanations],
    )


def transcription_sample(block: S15bOutput, n: int = SAMPLE_SIZE, seed: str = "AT-15B") -> List[SampleRow]:
    """The first ``n`` rows when ordered by the SHA-256 of ``seed|item_key`` (deterministic; a short block gives all its rows)."""
    ordered = sorted(block.rows, key=lambda r: hashlib.sha256(f"{seed}|{r.item_key}".encode("utf-8")).hexdigest())
    return [
        SampleRow(item_key=r.item_key, nct_id=r.nct_id, role=r.role, measure_text=r.measure.text, time_frame_text=r.time_frame.text if r.time_frame else "")
        for r in ordered[: max(n, 0)]
    ]


def _cell(value: str) -> str:
    value = value.replace("\t", " ").replace("\n", " ").replace("\r", " ")
    return "'" + value if value.startswith(_FORMULA_START) else value


def worksheet_tsv(sample: Sequence[SampleRow], header_lines: Sequence[str] = ()) -> str:
    """A tab-separated draft worksheet; the two blank columns are for the methodologist. Cells that start with a formula character get a leading quote."""
    lines = list(header_lines)
    lines.append("# DRAFT worksheet for a trial methodologist: compare each row with its registry page. Nothing is sent. Research use only.")
    lines.append("\t".join(COLUMNS))
    for row in sample:
        lines.append("\t".join(_cell(v) for v in (row.item_key, row.nct_id, row.role, row.measure_text, row.time_frame_text, "", "")))
    return "\n".join(lines) + "\n"
