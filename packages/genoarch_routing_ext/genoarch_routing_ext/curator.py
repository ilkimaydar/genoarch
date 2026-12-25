"""S08 task 11: the curator worksheet that goes with the novel-gene dossier (S08 section 4.5, backlog row 11, flag LICENCE). Built under DEFAULT_ASSUMED.

`genoarch_routing.build_dossier` already counts evidence items in the seven categories. This module turns that inventory into a worksheet for a person: one row
per item, grouped as the framework groups them (genetic: case-level, segregation, case-control; experimental: function, functional alteration, models and
rescue [SM17], read in the specification, not in the source), with blank review fields.

The platform never scores. No row, no total and no field holds points, a tier or a classification: those are left to a person applying the current ClinGen
SOP, which was NOT read here (UNVERIFIED) and whose terms are an open LICENCE reading. A person may record which SOP version they applied; the worksheet then
says so and still computes nothing. A retired dossier (a novelty check turned false) gives a retired worksheet.
"""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional, Sequence

from genoarch_routing.common import DOSSIER_LABEL, RoutingError
from genoarch_routing.contract import CATEGORIES
from genoarch_routing.dossier import is_retired

from .common_ext import ext_output, opaque_id
from .settings import DEFAULT_CURATOR, CuratorPolicy

GROUP_OF = {
    "case_level": "genetic",
    "segregation": "genetic",
    "case_control": "genetic",
    "function": "experimental",
    "functional_alteration": "experimental",
    "model_or_rescue": "experimental",
    "context": "context",
}
STATES = ("not_started", "reviewed", "needs_second_look")
ENTRY_KEYS = {"row_id", "state", "reviewer_ref"}  # nothing else can be recorded: no points, no tier, no class
SOP_UNREAD = "UNVERIFIED: the current ClinGen SOP and its terms were not read here. A person applies the SOP outside the platform."
SCOPE_LINE = "The platform counts items. It does not compute or store points, a tier or a classification."


def build_worksheet(dossier_output: Mapping[str, Any], *, policy: CuratorPolicy = DEFAULT_CURATOR) -> Dict[str, Any]:
    """The worksheet for the dossier of a sealed `build_dossier` output, as a sealed output. An abstained dossier gives an abstained worksheet (no rows).

    Rows are ordered by group, category order of the contract, then evidence edge id. `counts_check` recounts the rows against the dossier counts.
    """
    notes = [policy.note()]
    dossier = dossier_output.get("dossier")
    if dossier is None:
        return ext_output("ABSTAINED", notes, cascade_status="ABSTAINED", abstention=dossier_output["abstention"], worksheet=None)
    items = sorted(dossier["items"], key=lambda item: (CATEGORIES.index(item["category"]), item["evidence_edge_id"]))
    rows: List[Dict[str, Any]] = []
    for item in items:
        body = {"category": item["category"], "evidence_edge_id": item["evidence_edge_id"]}
        rows.append(
            {
                "row_id": opaque_id("ws_", body, 10),
                "group": GROUP_OF[item["category"]],
                "category": item["category"],
                "evidence_edge_id": item["evidence_edge_id"],
                "pin_id": item.get("pin_id"),
                "platform_note": item["note"],
                "curator_state": "not_started",
                "reviewer_ref": None,
            }
        )
    recount = {category: sum(1 for row in rows if row["category"] == category) for category in CATEGORIES}
    retired = is_retired(dossier)
    sop = (
        SOP_UNREAD
        if policy.sop_version_recorded_by_person is None
        else "A person recorded the SOP version they apply: " + str(policy.sop_version_recorded_by_person) + ". Not checked here."
    )
    worksheet = {
        "gene_symbol": dossier["gene_symbol"],
        "label": DOSSIER_LABEL,
        "state": "retired" if retired else "open",
        "sop": sop,
        "scope_line": SCOPE_LINE,
        "rows": rows,
        "counts_check": {"matches_dossier": recount == dossier["counts"], "recount": recount},
        "gaps": list(dossier["gaps"]),
    }
    return ext_output("ANSWERED", notes, worksheet=worksheet)


def record_reviews(worksheet_output: Mapping[str, Any], entries: Sequence[Mapping[str, Any]], *, policy: CuratorPolicy = DEFAULT_CURATOR) -> Dict[str, Any]:
    """A new sealed worksheet with the review states a person entered (`row_id`, `state`, `reviewer_ref`). The input is not changed.

    Any other key (points, tier, class, score, a note) is refused, because the platform stores no classification; an unknown row or state is refused.
    """
    worksheet = worksheet_output.get("worksheet")
    if worksheet is None:
        raise RoutingError("there is no worksheet to review")
    rows = {row["row_id"]: dict(row) for row in worksheet["rows"]}
    for entry in entries:
        if set(entry) - ENTRY_KEYS or set(entry) != ENTRY_KEYS:
            raise RoutingError("a review entry holds exactly row_id, state and reviewer_ref; points, tiers and notes are not stored here")
        if entry["row_id"] not in rows or entry["state"] not in STATES or not str(entry["reviewer_ref"]).startswith("usr_"):
            raise RoutingError("a review entry names an unknown row, an unknown state or a reviewer that is not an account reference")
        rows[entry["row_id"]]["curator_state"] = entry["state"]
        rows[entry["row_id"]]["reviewer_ref"] = entry["reviewer_ref"]
    updated = {**worksheet, "rows": [rows[row["row_id"]] for row in worksheet["rows"]]}
    return ext_output("ANSWERED", worksheet_output["default_assumed"], worksheet=updated)


def progress(worksheet_output: Mapping[str, Any]) -> Optional[Dict[str, int]]:
    """Counts of rows per review state; None for an abstained worksheet."""
    worksheet = worksheet_output.get("worksheet")
    if worksheet is None:
        return None
    return {state: sum(1 for row in worksheet["rows"] if row["curator_state"] == state) for state in STATES}
