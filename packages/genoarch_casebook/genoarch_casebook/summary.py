"""The ledger summary (8i, SX3-20): counts only, a fixed label, no rate, and a counts-only CSV in which cells of 1 to 4 print as `<5`.

Spec sections 2 and 4.8: the summary shows counts, a fixed label and no rate. Unreported outcomes are their own count and never a failure.
Suggestions from public registries are counted only as suggestions; a person-confirmed outcome is the only way a registry event reaches the
counts. Outcomes dated on or before the hypothesis as-of date stay apart (`n_pre_asof_only`).
"""

from __future__ import annotations

from typing import Any, Mapping, Optional, Sequence

from .abstain import SX3Abstention, make_abstention
from .common import Pin, StrictModel, output_hash_of, text_hash
from .ledger import effective_entries, timeline_of
from .vocab import SUMMARY_LABEL, SUPPRESS_BELOW


class Counts(StrictModel):
    """The counts of spec section 2 (`S8iSummary.counts`)."""

    n_active_hypotheses: int
    n_with_prospective_outcome: int
    n_pre_asof_only: int
    n_not_reported: int
    n_tombstoned: int
    by_kind: dict[str, int]
    candidates: dict[str, int]


class CsvInfo(StrictModel):
    """`csv:{name, sha256, suppressed_cells}`: the export's name, the hash of its text and how many cells print as `<5`."""

    name: str
    sha256: str
    suppressed_cells: int


class S8iSummary(StrictModel):
    """The summary envelope (spec section 2)."""

    status: str
    abstention: None = None
    abstentions: list[SX3Abstention]
    counts: Counts
    label: str
    csv: CsvInfo
    timeline_example: Optional[dict[str, Any]]
    pins: list[Pin]
    knowledge_asof: str
    output_hash: str


def count_entries(entries: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Counts over the effective entries. A hypothesis has a prospective outcome when some effective outcome of it is dated after its as-of date."""
    effective = effective_entries(entries)
    hypotheses = [entry for entry in effective if entry["kind"] == "hypothesis" and entry["state"] == "active"]
    tombstones = [entry for entry in effective if entry["kind"] == "hypothesis" and entry["state"] == "tombstoned"]
    outcomes = [entry for entry in effective if entry["kind"] == "outcome"]
    by_kind: dict[str, int] = {}
    with_prospective = pre_only = not_reported = 0
    for hypothesis in hypotheses:
        events = [item for item in outcomes if item["hypothesis_hash"] == hypothesis["hypothesis_hash"]]
        prospective = [item for item in events if item["event_date"] > hypothesis["asof"]]
        if prospective:
            with_prospective += 1
            for item in prospective:
                label = item["outcome_kind"] if item["result"] is None else f"{item['outcome_kind']}:{item['result']}"
                by_kind[label] = by_kind.get(label, 0) + 1
        elif events:
            pre_only += 1
        else:
            not_reported += 1
    candidates = {"suggested": 0, "accepted": 0, "dismissed": 0}
    for entry in effective:
        if entry["kind"] == "candidate":
            candidates[entry["state"]] += 1
    return {
        "n_active_hypotheses": len(hypotheses),
        "n_with_prospective_outcome": with_prospective,
        "n_pre_asof_only": pre_only,
        "n_not_reported": not_reported,
        "n_tombstoned": len(tombstones),
        "by_kind": dict(sorted(by_kind.items())),
        "candidates": candidates,
    }


def small_cell(count: int) -> str:
    """A count for the export: `<5` for 1 to 4, the number otherwise (zero prints as 0)."""
    return "<5" if 1 <= count < SUPPRESS_BELOW else str(count)


def csv_rows(counts: Mapping[str, Any]) -> list[tuple[str, str]]:
    """The metric and count rows of the counts-only export, suppression applied. It holds no case reference, key or date."""
    rows: list[tuple[str, int]] = [
        ("hypotheses_active", counts["n_active_hypotheses"]),
        ("with_prospective_outcome", counts["n_with_prospective_outcome"]),
        ("pre_asof_only", counts["n_pre_asof_only"]),
        ("not_reported", counts["n_not_reported"]),
        ("tombstoned", counts["n_tombstoned"]),
    ]
    groups: dict[str, int] = {}
    for kind, value in counts["by_kind"].items():
        group = kind.split(":")[0]
        groups[group] = groups.get(group, 0) + value
    rows += [(f"events_{group}", value) for group, value in sorted(groups.items())]
    rows += [(f"candidates_{state}", value) for state, value in counts["candidates"].items()]
    return [(metric, small_cell(value)) for metric, value in rows]


def csv_text(counts: Mapping[str, Any]) -> str:
    """The export text: a header line, then one `metric,count` line per row, each ended by a line feed."""
    return "metric,count\n" + "".join(f"{metric},{value}\n" for metric, value in csv_rows(counts))


def summary_abstentions(counts: Mapping[str, Any]) -> list[SX3Abstention]:
    """The two notices of the summary: unreported hypotheses (never failures) and unconfirmed suggestions."""
    notices: list[SX3Abstention] = []
    if counts["n_not_reported"] > 0:
        notices.append(make_abstention("outcome_not_reported", {"n": counts["n_not_reported"]}, n=counts["n_not_reported"]))
    if counts["candidates"]["suggested"] > 0:
        notices.append(make_abstention("candidate_unconfirmed", {"n": counts["candidates"]["suggested"]}, n=counts["candidates"]["suggested"]))
    return notices


def summarize(entries: Sequence[Mapping[str, Any]], *, ledger_pin: Pin, knowledge_asof: str, csv_name: str = "8i_counts.csv") -> dict[str, Any]:
    """Build the S8iSummary output (as plain JSON values) from the ledger entries."""
    counts = count_entries(entries)
    text = csv_text(counts)
    example = _example_timeline(entries)
    body: dict[str, Any] = {
        "status": "ANSWERED",
        "abstention": None,
        "abstentions": [item.model_dump(mode="json") for item in summary_abstentions(counts)],
        "counts": counts,
        "label": SUMMARY_LABEL,
        "csv": {"name": csv_name, "sha256": text_hash(text), "suppressed_cells": sum(1 for _, value in csv_rows(counts) if value == "<5")},
        "timeline_example": example,
        "pins": [ledger_pin.model_dump(mode="json")],
        "knowledge_asof": knowledge_asof,
    }
    body["output_hash"] = output_hash_of(body)
    return S8iSummary.model_validate(body).model_dump(mode="json")


def _example_timeline(entries: Sequence[Mapping[str, Any]]) -> Optional[dict[str, Any]]:
    """The timeline of the first hypothesis that has a corrected outcome, or None when no outcome was ever corrected."""
    for entry in entries:
        if entry["kind"] == "outcome" and entry.get("supersedes"):
            return timeline_of(entries, entry["hypothesis_hash"])
    return None
