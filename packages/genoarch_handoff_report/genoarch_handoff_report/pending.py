"""The named pending-decision gate (IFC02 adapter AD28): rows that need a spec edit, a package change or an owner choice are recorded, never passed or hidden.

A caller asks `decision(row_id, chosen)`. Without a recorded choice the gate raises `PendingDecision`, so an end-to-end run reports the row as PENDING with
its id.
`chosen` is a plain mapping that the caller read from wherever the owner's answers live; this module reads no file. The report-model choice (theme TH22, row
IF02-067) is kept as an owner item: `report_model_choice` never returns a default.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Mapping, Optional

from .codes import HandoffRefusal


@dataclass(frozen=True)
class OpenItem:
    """One open row: the IFC02 row id, the IFC04 theme, what kind of change settles it, what is open (own words) and what would settle it."""

    row_id: str
    theme: str
    kind: str
    what: str
    needs: str


OPEN_ITEMS: tuple[OpenItem, ...] = (
    OpenItem(
        "IF02-007",
        "TH20",
        "SPEC_EDIT",
        "SB6 sends a methylation lane that the S07 lane list does not have",
        "amend the S07 lane list (SB6-01) before 7d merges; make the SB6 resolving steps a list of action and quantity",
    ),
    OpenItem(
        "IF02-016",
        "TH04",
        "OWNER_DECISION",
        "the gene identifier is written four ways across S05, S06, S08 and the target stages",
        "the owner picks the HGNC id as the join key and the symbol as the label",
    ),
    OpenItem(
        "IF02-019",
        "TH24",
        "PACKAGE_CHANGE",
        "SB7 adds a consent scope for repository deposit that the governance scope list lacks",
        "a patch to genoarch_schema; the deposit export stays refused until then",
    ),
    OpenItem(
        "IF02-020",
        "TH24",
        "PACKAGE_CHANGE",
        "the S08 consent attestation has fewer fields than the schema Attestation",
        "S08 imports the schema model; no adapter creates an attestation",
    ),
    OpenItem(
        "IF02-021",
        "TH20",
        "OWNER_DECISION",
        "S08 never reads the S07 corroboration label",
        "the owner decides whether S08 candidates gain the label and whether a contradicted label gates export",
    ),
    OpenItem(
        "IF02-031",
        "TH04",
        "SPEC_EDIT",
        "S05 allows a hypothesis with no disease id while the S17 contract needs a string",
        "the S17 contract edit AM04 (optional disease id); the adapter in disease.py is built under that default",
    ),
    OpenItem(
        "IF02-051",
        "TH13",
        "OWNER_DECISION",
        "S07 abstention codes have no stated A10 reason",
        "the S07 owner adds a reason per code; the IFC02 table in picks.py is the default",
    ),
    OpenItem("IF02-070", "TH22", "SPEC_EDIT", "S17 has one audience while the viewer expects four", "S17 states that other audiences are out of scope"),
    OpenItem(
        "IF02-071",
        "TH22",
        "SPEC_EDIT",
        "the viewer's statement items have no defined shape",
        "define statement items as an id and a text from the dossier fixed ids",
    ),
    OpenItem(
        "IF02-090",
        "TH24",
        "PACKAGE_CHANGE",
        "the question record cgr/1.1 does not fit the closed governance record cgr/1.0",
        "a genoarch_schema change; genoarch_entry carries its own model today",
    ),
    OpenItem(
        "IF02-095",
        "TH24",
        "OWNER_DECISION",
        "the intake package has no question mode",
        "the owner confirms with the S19 builder whether question mode is in scope",
    ),
    OpenItem(
        "IF02-096", "TH24", "SPEC_EDIT", "consent event kinds and governance record statuses are different lists", "add a kind-to-status table to SX1 F1c"
    ),
    OpenItem(
        "IF02-099", "TH24", "PACKAGE_CHANGE", "the closed run record has no policy or settings_tried field", "optional fields in genoarch_schema by patch"
    ),
    OpenItem(
        "IF02-103",
        "TH24",
        "PACKAGE_CHANGE",
        "the run seal fields are not in the closed run records",
        "keep the seal as a separate record, or optional fields by patch",
    ),
    OpenItem(
        "IF02-107",
        "TH25",
        "SPEC_EDIT",
        "a replay with substitute inputs is not a replay",
        "SX2 states that substitute inputs make a new run with the outcome not comparable",
    ),
    OpenItem(
        "IF02-109",
        "TH25",
        "SPEC_EDIT",
        "the exporter behind the local RO-Crate export is not named",
        "name the exporter in SX2 (genoarch_prov already builds the crate)",
    ),
    OpenItem(
        "IF02-112",
        "TH22",
        "SPEC_EDIT",
        "the S17 profile list has one word while SX3 17f sends another",
        "widen the S17 profile list to phase_a and limits_view",
    ),
    OpenItem(
        "IF02-114", "TH02", "OWNER_DECISION", "a case reference is random in SX3 and a keyed digest in SX2", "the owner picks one rule for case references"
    ),
    OpenItem(
        "IF02-123",
        "TH26",
        "SPEC_EDIT",
        "the sign-off field that holds a classification string has no name",
        "S17 names it and marks it human-entered; the deposit step refuses anything the platform wrote",
    ),
    OpenItem(
        "IF02-130",
        "TH24",
        "OWNER_DECISION",
        "the kind A demo case has no genotype, so the variant stages cannot run on it",
        "state that it replays Step 1 only; the integration step skips S04 to S08 and says so",
    ),
)
BY_ROW: dict[str, OpenItem] = {item.row_id: item for item in OPEN_ITEMS}
REPORT_MODEL_OPTIONS = ("dossier", "s17_report", "openapi_report")  # the three models of row IF02-067; TH22 option (a) prefers the first as the render model


class PendingDecision(HandoffRefusal):
    """Raised by `decision` when no choice is recorded. `row_id` names the open row, or is None when the caller's id is not an open row (never repeated)."""

    def __init__(self, row_id: Optional[str]) -> None:
        super().__init__("HR-PENDING", row_id)
        self.row_id = row_id


def load_decisions(text: str) -> dict[str, Any]:
    """The owner's recorded choices from JSON text (the caller reads the file): an object whose keys are row ids or theme ids and whose values are not null."""
    try:
        data = json.loads(text)
    except ValueError:
        raise HandoffRefusal("HR-PENDING", "decisions_text") from None
    if not isinstance(data, dict):
        raise HandoffRefusal("HR-PENDING", "decisions_text")
    return {str(key): value for key, value in data.items() if value is not None}


def decision(row_id: str, chosen: Optional[Mapping[str, Any]] = None) -> Any:
    """The recorded choice for an open row, or `PendingDecision`. An id that is not an open row is refused the same way (nothing is passed by accident)."""
    if row_id not in BY_ROW or not chosen or row_id not in chosen:
        raise PendingDecision(row_id if row_id in BY_ROW else None)  # the caller's id is repeated only when it is an open row (VER18-019)
    return chosen[row_id]


def report_model_choice(chosen: Optional[Mapping[str, Any]] = None) -> str:
    """Which of the three report models is the render model (theme TH22). The owner's item: there is no default, and a value outside the three is refused."""
    value = (chosen or {}).get("TH22") or (chosen or {}).get("IF02-067")
    if value not in REPORT_MODEL_OPTIONS:
        raise PendingDecision("IF02-067")
    return str(value)


def pending_register(chosen: Optional[Mapping[str, Any]] = None) -> list[dict[str, str]]:
    """One line per open row with its state, PENDING or CHOSEN, in row order. This is what an end-to-end run prints instead of passing the rows."""
    lines = []
    for item in OPEN_ITEMS:
        state = "CHOSEN" if chosen and item.row_id in chosen else "PENDING"
        lines.append({"row_id": item.row_id, "theme": item.theme, "kind": item.kind, "state": state, "what": item.what, "needs": item.needs})
    return lines


__all__ = [
    "BY_ROW",
    "OPEN_ITEMS",
    "REPORT_MODEL_OPTIONS",
    "OpenItem",
    "PendingDecision",
    "decision",
    "load_decisions",
    "pending_register",
    "report_model_choice",
]
