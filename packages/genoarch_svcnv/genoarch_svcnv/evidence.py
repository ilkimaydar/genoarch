"""Per-call evidence items: what each member call and each annotation contributed to an event, as a flat list a reader can check line by line.

Every item is `{id, kind, source, status, value}` plus `points` (hundredths) where it moved the rubric. Statuses say what kind of knowledge it is:
`observed`, `precise`,
`imprecise`, `not_scored` (a missing or unscored dosage row is not benign, S20 §7), `ABSENT_NOT_CERTIFIED`, `none` (no calibration), `human_entered`.
Nothing here is a probability.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Optional

from .models import Event, SvCall


def build_evidence(
    event: Event,
    calls: Sequence[SvCall],
    gene_parts: Sequence[dict[str, Any]],
    dosage_flags: Sequence[dict[str, Any]],
    unscored: Sequence[str],
    snapshot_version: str,
    freq: dict[str, Any],
    recurrent: Sequence[dict[str, Any]],
    cnv: Optional[dict[str, Any]],
    user_items: Sequence[dict[str, Any]],
) -> list[dict[str, Any]]:
    """The ordered evidence list of one event: call records, breakpoint precision, genes, dosage, frequency, recurrence, origin, rubric sections, user
    evidence."""
    items: list[dict[str, Any]] = []

    def add(kind: str, source: str, status: str, value: Any, points: Optional[int] = None) -> None:
        item: dict[str, Any] = {"id": f"{event.id}#{len(items) + 1}", "kind": kind, "source": source, "status": status, "value": value}
        if points is not None:
            item["points"] = points
        items.append(item)

    by_id = {c.call_id: c for c in calls}
    for member in event.members:
        call = by_id[member]
        add(
            "call_record",
            f"caller {call.caller}",
            "imprecise" if call.imprecise else "precise",
            {
                "call_id": call.call_id,
                "type": call.svtype,
                "pos": call.pos,
                "end": call.end,
                "ci_pos": list(call.ci_pos),
                "ci_end": list(call.ci_end),
                "line": call.line_no,
            },
        )
    add("caller_support", "merge", "observed", {"callers": list(event.callers), "calls": len(event.members)})
    add(
        "breakpoint_interval",
        "merge",
        "imprecise" if event.imprecise or event.ci_start != (0, 0) or event.ci_end != (0, 0) else "precise",
        {"ci_start": list(event.ci_start), "ci_end": list(event.ci_end)},
    )
    for part in gene_parts:
        add("gene_overlap", "gene table", "observed", {k: part[k] for k in ("symbol", "part", "exons_hit", "n_exons")})
    for flag in dosage_flags:
        add("dosage_flag", f"dosage snapshot {snapshot_version}", "observed", dict(flag))
    for symbol in unscored:
        add("dosage_flag", f"dosage snapshot {snapshot_version}", "not_scored", {"gene": symbol})
    add(
        "population_frequency", str(freq["dataset"]) if freq.get("dataset") else "no frequency table injected", str(freq["state"]), {"matches": freq["matches"]}
    )
    for region in recurrent:
        add("recurrent_region", "recurrent-region table", "observed", dict(region))
    add("origin", "genotypes in the input", "observed" if event.origin != "unknown" else "not_assessed", {"origin": event.origin})
    if cnv is not None:
        for section, points in cnv["sections"].items():
            add("rubric_section", f"ruleset {cnv['ruleset']}", "observed", {"section": section}, int(points))
        add("rubric_class", f"ruleset {cnv['ruleset']}", cnv["call"]["status"], {"tier_rubric": cnv["tier_rubric"], "tier_range": cnv["tier_range"]})
        add("calibration", "S20 §5", "none", {"p_calibrated": None, "guarantee": "none"})
    for item in user_items:
        add("user_evidence", "entered by a person", "human_entered", {"code": item["code"], "citation": item["citation"]}, int(item["points"]))
    return items
