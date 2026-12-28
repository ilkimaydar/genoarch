"""Sidecar table export of the 11e reading list (SB10-20; decision SB10-D10, default: a sidecar table, not a Phenopacket).

Treatment-related Phenopacket fields are not read and dose slots are possible there (SB10 section "Conflicts with neighbouring specifications", SF4
and SB1-C17), so
v1 exports a flat table with one row per report and nothing else. The columns hold the design, the size band, the outcome category, the harm flag, the
licence class
and the status; they hold no free text, no intervention name and no score. A report is never ranked: the rows keep the order of the reading list.
"""

from typing import Any, Dict, List

from .defaults import DEFAULTS, Settings, assumption_rows

COLUMNS = ("id", "group", "first_pub", "first_index", "design", "size_band", "outcome_category", "harm_reported", "licence_class", "status")


class ExportRefused(ValueError):
    """The export form is not built (a Phenopacket export is not built; SB10-D10 default is the sidecar)."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def sidecar_rows(out11e: Dict[str, Any], settings: Settings = DEFAULTS) -> List[Dict[str, Any]]:
    """One row per report of an 11e output, in the order of the list. A non-sidecar setting refuses (`EXPORT_FORM_NOT_BUILT`)."""
    if settings.export_form != "sidecar":
        raise ExportRefused("EXPORT_FORM_NOT_BUILT")
    group_of = {member: group["id"] for group in out11e.get("groups", []) for member in group.get("members", [])}
    rows = []
    for report in out11e.get("reports", []):
        outcome = report.get("outcome") or {}
        rows.append(
            {
                "id": report["id"],
                "group": group_of.get(report["id"], ""),
                "first_pub": report.get("first_pub", ""),
                "first_index": report.get("first_index", ""),
                "design": report.get("design", ""),
                "size_band": (report.get("n_reported") or {}).get("size_band", ""),
                "outcome_category": outcome.get("category", ""),
                "harm_reported": bool(outcome.get("harm_reported", False)),
                "licence_class": report.get("licence_class", ""),
                "status": report.get("status", ""),
            }
        )
    return rows


def sidecar_table(out11e: Dict[str, Any], settings: Settings = DEFAULTS) -> Dict[str, Any]:
    """The export object: the column list, the rows and the DEFAULT_ASSUMED label of decision SB10-D10."""
    return {"columns": list(COLUMNS), "rows": sidecar_rows(out11e, settings), "default_assumed": assumption_rows(settings, ("export_form", "drugcentral_ids"))}


def to_tsv(table: Dict[str, Any]) -> str:
    """The tab-separated text of a sidecar table (deterministic; no quoting is needed because no column holds free text)."""
    lines = ["\t".join(table["columns"])]
    for row in table["rows"]:
        lines.append("\t".join(str(row[c]).lower() if isinstance(row[c], bool) else str(row[c]) for c in table["columns"]))
    return "\n".join(lines) + "\n"
