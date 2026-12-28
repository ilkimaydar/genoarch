"""The mapping of L8 decisions to Phenopacket interpretation statuses (SL08 2.4 last paragraph, backlog task 12, in part).

retain is CANDIDATE, reject is REJECTED, unresolved is UNKNOWN_STATUS. The statuses SOLVED, CONTRIBUTORY and CAUSATIVE are never emitted: a
decision in this layer is research triage by an investigator, so the output set is closed and `assert_no_causal_status` fails on any nested value
that is one of the three. The rows are `GenomicInterpretation` objects with the field names that `genoarch_interop` lists (UNVERIFIED against the
Phenopacket schema pages; the `Update` message that SL08 task 12 asks to read was not read). They are not placed inside an `Interpretation`: that
message nests them under a `Diagnosis`, which needs a disease this layer does not have and which the research-use-only line keeps out of exports.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from .models import Decision

__all__ = ["CAUSAL_STATUSES", "STATUS_MAP", "assert_no_causal_status", "genomic_interpretations", "interpretation_status"]

STATUS_MAP = {"retain": "CANDIDATE", "reject": "REJECTED", "unresolved": "UNKNOWN_STATUS"}
CAUSAL_STATUSES = ("SOLVED", "CONTRIBUTORY", "CAUSATIVE")


def interpretation_status(decision: str) -> str:
    """The Phenopacket interpretation status for a decision (`KeyError` with fixed text for anything that is not retain, reject or unresolved)."""
    try:
        return STATUS_MAP[decision]
    except KeyError:
        raise KeyError("a decision is retain, reject or unresolved") from None


def assert_no_causal_status(value: Any) -> None:
    """Raise `ValueError` when any string anywhere in `value` is SOLVED, CONTRIBUTORY or CAUSATIVE (the walk covers keys, values and lists)."""
    if isinstance(value, str):
        if value.strip().upper() in CAUSAL_STATUSES:
            raise ValueError("a causal or solved status is never emitted")
    elif isinstance(value, dict):
        for key, inner in value.items():
            assert_no_causal_status(key)
            assert_no_causal_status(inner)
    elif isinstance(value, (list, tuple)):
        for inner in value:
            assert_no_causal_status(inner)


def genomic_interpretations(decisions: Iterable[Decision], *, subject_id: str) -> list[dict[str, Any]]:
    """One `GenomicInterpretation` row per decision, sorted by candidate. `subject_id` is the pseudonymous case subject id the caller chose."""
    rows = []
    for decision in sorted(decisions, key=lambda d: (d.subject.gene, d.subject.variant or "")):
        row: dict[str, Any] = {
            "subjectOrBiosampleId": subject_id,
            "interpretationStatus": interpretation_status(decision.decision),
            "gene": {"symbol": decision.subject.gene},
        }
        if decision.subject.variant is not None:
            row["variantInterpretation"] = {"variationDescriptor": {"label": decision.subject.variant}}
        rows.append(row)
    assert_no_causal_status(rows)
    return rows
