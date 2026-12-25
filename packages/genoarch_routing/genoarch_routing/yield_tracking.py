"""Step 8f: yield tracking, counts of solved, unsolved and not-reported cases (SB7 section 4 8f, tasks SB7-10 to SB7-12). Counts only.

A researcher enters an outcome for a case in an append-only ledger; nothing is inferred. Outcome words follow the Phenopacket progress vocabulary that SB7
cites (UNKNOWN_PROGRESS, IN_PROGRESS, COMPLETED, SOLVED, UNSOLVED). No entry, and UNKNOWN_PROGRESS, count as NOT REPORTED, never as unsolved. Entries are
dated by month, superseded and never edited; the ledger is local (the caller chooses the file). The closed lists (case types, client labels, routes)
are passed in by the caller: the client-label list is the owner's (F2a, SB7-D5), and no list is invented here.

The two bounds follow the SB7 text: `solved_over_all = solved / all cases`; `solved_over_reported = solved / (solved + unsolved + completed)`. They are
bounds on a researcher-entered ledger, not a performance estimate; the output says so.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from .common import CELL_FLOOR, RoutingError, envelope, make_abstention, seal

OUTCOMES = ("SOLVED", "UNSOLVED", "IN_PROGRESS", "COMPLETED", "UNKNOWN_PROGRESS")
GENE_STATUS = ("CANDIDATE", "CONTRIBUTORY", "CAUSATIVE")
BUCKET = {
    "SOLVED": "solved",
    "UNSOLVED": "unsolved",
    "IN_PROGRESS": "in_progress",
    "COMPLETED": "other_final",
    "UNKNOWN_PROGRESS": "not_reported",
    None: "not_reported",
}
KEYS = ("solved", "unsolved", "in_progress", "other_final", "not_reported")
LABEL = "Counts entered by researchers. Not a performance estimate."
ENTRY_KEYS = {"entry_id", "case_ref", "month", "outcome", "gene_status", "route", "supersedes", "snapshot"}
_CASE_REF = re.compile(r"^cr_[A-Za-z0-9]{2,32}$")
_ENTRY_ID = re.compile(r"^en_[A-Za-z0-9_]{1,32}$")
_MONTH = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
CSV_HEADER = "dimension,value,solved,unsolved,in_progress,other_final,not_reported"


def cell(value: int) -> str:
    """One CSV cell: 0 prints "0", 1 to 4 print "<5", larger counts print as numbers (SB7-D5 default threshold 5)."""
    return "0" if value == 0 else ("<" + str(CELL_FLOOR) if value < CELL_FLOOR else str(value))


class Ledger:
    """An append-only yield ledger: a registry of cases (closed-list attributes only) and dated outcome entries. No free text, no case identifier."""

    def __init__(self, closed_lists: Mapping[str, Sequence[str]]) -> None:
        for name in ("case_type", "client_label", "route"):
            if not closed_lists.get(name):
                raise RoutingError("the closed list " + name + " is missing")
        self.closed_lists = {name: list(values) for name, values in closed_lists.items()}
        self._registry: Dict[str, Dict[str, Any]] = {}
        self._entries: List[Dict[str, Any]] = []

    @property
    def registry(self) -> List[Dict[str, Any]]:
        return [dict(row) for row in self._registry.values()]

    @property
    def entries(self) -> List[Dict[str, Any]]:
        return [dict(entry) for entry in self._entries]

    def register_case(self, case_ref: str, case_type: str, client_label: str, last_abstain_stage: Optional[str] = None) -> None:
        if not _CASE_REF.match(case_ref or ""):
            raise RoutingError("case_ref is not a random reference of the form cr_ plus letters or digits")
        if case_type not in self.closed_lists["case_type"] or client_label not in self.closed_lists["client_label"]:
            raise RoutingError("case_type or client_label is outside its closed list")
        if case_ref in self._registry:
            raise RoutingError("case_ref is already registered")
        self._registry[case_ref] = {"case_ref": case_ref, "case_type": case_type, "client_label": client_label, "last_abstain_stage": last_abstain_stage}

    def add_entry(self, entry: Mapping[str, Any]) -> None:
        """Append one outcome entry. A correction is a new entry with `supersedes` set to the entry id it replaces; nothing is edited."""
        unknown = sorted(set(entry) - ENTRY_KEYS)
        if unknown:
            raise RoutingError("entry has fields outside the closed schema: " + ", ".join(unknown))
        if not _ENTRY_ID.match(str(entry.get("entry_id", ""))) or any(e["entry_id"] == entry["entry_id"] for e in self._entries):
            raise RoutingError("entry_id is malformed or already used")
        if not _CASE_REF.match(str(entry.get("case_ref", ""))) or not _MONTH.match(str(entry.get("month", ""))):
            raise RoutingError("case_ref or month is malformed")
        if entry.get("outcome") not in OUTCOMES:
            raise RoutingError("outcome is not in the closed vocabulary")
        if entry.get("gene_status") not in (None,) + GENE_STATUS:
            raise RoutingError("gene_status is not in the closed vocabulary")
        if entry.get("route") is not None and entry["route"] not in self.closed_lists["route"]:
            raise RoutingError("route is outside its closed list")
        snap = entry.get("snapshot") or {}
        if snap.get("case_type") not in self.closed_lists["case_type"] or snap.get("client_label") not in self.closed_lists["client_label"]:
            raise RoutingError("snapshot attributes are outside their closed lists")
        target = entry.get("supersedes")
        if target is not None and not any(e["entry_id"] == target and e["case_ref"] == entry["case_ref"] for e in self._entries):
            raise RoutingError("supersedes must name an earlier entry of the same case")
        self._entries.append(
            {
                "entry_id": entry["entry_id"],
                "case_ref": entry["case_ref"],
                "month": entry["month"],
                "outcome": entry["outcome"],
                "gene_status": entry.get("gene_status"),
                "route": entry.get("route"),
                "supersedes": target,
                "snapshot": {"case_type": snap["case_type"], "client_label": snap["client_label"]},
            }
        )

    def purge_case(self, case_ref: str) -> None:
        """Delete the registry row of a case (retention purge). Its entries stay with their snapshots, so a solved case still counts (check F6)."""
        self._registry.pop(case_ref, None)

    def dumps(self) -> str:
        """The ledger as JSON lines (sorted keys): one `closed_lists` line, then registry rows, then entries."""
        lines = [json.dumps({"closed_lists": self.closed_lists}, sort_keys=True)]
        lines += [json.dumps({"registry": row}, sort_keys=True) for row in self._registry.values()]
        lines += [json.dumps({"entry": entry}, sort_keys=True) for entry in self._entries]
        return "\n".join(lines) + "\n"

    @classmethod
    def loads(cls, text: str) -> "Ledger":
        rows = [json.loads(line) for line in text.splitlines() if line.strip()]
        if not rows or "closed_lists" not in rows[0]:
            raise RoutingError("the ledger file has no closed_lists line")
        ledger = cls(rows[0]["closed_lists"])
        for row in rows[1:]:
            if "registry" in row:
                reg = row["registry"]
                ledger.register_case(reg["case_ref"], reg["case_type"], reg["client_label"], reg.get("last_abstain_stage"))
            elif "entry" in row:
                ledger.add_entry(row["entry"])
            else:
                raise RoutingError("a ledger line is neither a registry row nor an entry")
        return ledger

    def save(self, path: Path) -> None:
        """Write the ledger to a local file the caller names (local-first store, SB7-10). No other destination exists."""
        Path(path).write_text(self.dumps(), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "Ledger":
        return cls.loads(Path(path).read_text(encoding="utf-8"))


def current_entries(entries: Iterable[Mapping[str, Any]], as_of: Optional[str] = None) -> Dict[str, Mapping[str, Any]]:
    """The entry that stands for each case on a month (`as_of` as `YYYY-MM`, inclusive; None for now): entries in view that no later entry supersedes.

    If several stand (no `supersedes` link between them), the one with the greatest (month, entry_id) wins. This is the as-of replay of check F5.
    """
    visible = [e for e in entries if as_of is None or e["month"] <= as_of]
    replaced = {e["supersedes"] for e in visible if e.get("supersedes")}
    standing = [e for e in visible if e["entry_id"] not in replaced]
    best: Dict[str, Mapping[str, Any]] = {}
    for entry in sorted(standing, key=lambda e: (e["month"], e["entry_id"])):
        best[entry["case_ref"]] = entry
    return best


def tally(ledger: Ledger, as_of: Optional[str] = None) -> Dict[str, Any]:
    """Counts by bucket overall, by case type, by client label, solved cases by route, and the stage where unsolved cases stalled."""
    standing = current_entries(ledger.entries, as_of)
    universe: Dict[str, Dict[str, Any]] = {
        row["case_ref"]: {"case_type": row["case_type"], "client_label": row["client_label"], "stage": row["last_abstain_stage"]} for row in ledger.registry
    }
    for ref, entry in standing.items():  # a purged case survives through its entry snapshot
        universe.setdefault(ref, dict(entry["snapshot"], stage=None))
    result: Dict[str, Any] = {"overall": dict.fromkeys(KEYS, 0), "case_type": {}, "client_label": {}, "route_solved": {}, "stalled_at": {}}
    for ref, attrs in universe.items():
        entry = standing.get(ref)
        bucket = BUCKET[entry["outcome"] if entry else None]
        result["overall"][bucket] += 1
        for dim in ("case_type", "client_label"):
            result[dim].setdefault(attrs[dim], dict.fromkeys(KEYS, 0))[bucket] += 1
        if bucket == "solved" and entry and entry.get("route"):
            result["route_solved"][entry["route"]] = result["route_solved"].get(entry["route"], 0) + 1
        if bucket != "solved" and attrs.get("stage"):
            result["stalled_at"][attrs["stage"]] = result["stalled_at"].get(attrs["stage"], 0) + 1
    return result


def bounds(counts: Mapping[str, int]) -> Dict[str, Optional[float]]:
    """The two bounds, rounded to 4 decimals. `solved_over_reported` is None when no case has a final-or-open reported outcome of those three kinds."""
    total = sum(counts[key] for key in KEYS)
    reported = counts["solved"] + counts["unsolved"] + counts["other_final"]
    return {
        "solved_over_all": round(counts["solved"] / total, 4) if total else None,
        "solved_over_reported": round(counts["solved"] / reported, 4) if reported else None,
    }


def render_csv(counts: Mapping[str, Any], closed_lists: Mapping[str, Sequence[str]]) -> Tuple[str, int]:
    """The counts-only CSV and the number of suppressed cells. Rows follow the closed-list order; no case reference, no date (check F3)."""
    rows: List[List[str]] = []
    for dim, key in (("case_type", "case_type"), ("client_label", "client_label")):
        for value in closed_lists[key]:
            if value in counts[dim]:
                rows.append([dim, value] + [cell(counts[dim][value][k]) for k in KEYS])
    for value in closed_lists["route"]:
        if value in counts["route_solved"]:
            rows.append(["route", value, cell(counts["route_solved"][value])] + ["NA"] * 4)
    suppressed = sum(1 for row in rows for c in row[2:] if c == "<" + str(CELL_FLOOR))
    lines = [CSV_HEADER]
    shown = [c for row in rows for c in row[2:] if c != "NA"]
    if rows and all(c == "<" + str(CELL_FLOOR) for c in shown):
        lines.append("# Every cell is suppressed: each count is below " + str(CELL_FLOOR) + ".")
    lines += [",".join(row) for row in rows]
    return "\n".join(lines) + "\n", suppressed


def run_yield(ledger: Ledger, *, as_of: Optional[str] = None, csv_name: str = "yield_counts.csv") -> Dict[str, Any]:
    """The yield dashboard data and its counts-only CSV. Returns `{"output": <sealed>, "csv": <text>}`.

    ABSTAINED with `outcome_not_reported` when no outcome entry is in view (every case then counts as not reported); otherwise ANSWERED. The bounds
    are in the output whenever any case is not reported (check F7). `as_of` is a month `YYYY-MM`.
    """
    if as_of is not None and not _MONTH.match(as_of):
        raise RoutingError("as_of must be a month written YYYY-MM")
    counts = tally(ledger, as_of)
    csv_text, suppressed = render_csv(counts, ledger.closed_lists)
    csv_info = {"name": csv_name, "sha256": "sha256:" + hashlib.sha256(csv_text.encode("utf-8")).hexdigest(), "suppressed_cells": suppressed}
    body = {k: counts[k] for k in ("overall", "case_type", "client_label", "route_solved")}
    visible = bool(current_entries(ledger.entries, as_of))
    abstention = None if visible else make_abstention("outcome_not_reported", {"entries_in_view": 0})
    out = envelope(
        "ANSWERED" if visible else "ABSTAINED",
        abstention=abstention,
        counts=body,
        bounds=bounds(counts["overall"]),
        stalled_at=counts["stalled_at"],
        csv=csv_info,
        label=LABEL,
    )
    return {"output": seal(out), "csv": csv_text}
