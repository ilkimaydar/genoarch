"""SB9-13: the sign-off drill and the share gate (OWNER SB9-D2; DEFAULT_ASSUMED).

SB9-D2 default: the OD-056 reviewer signs the 9b table, the OD-055 geneticist signs the 9c transcription, and a second person diffs both. Until then the
table is unsigned: zero `reachable` cells, criteria stay `prefill`. This package never signs anything for a person. What it builds is the DRILL: a
rehearsal of the sign-off on a COPY, with reference ids that begin `SYNTH-`, to show that the machinery responds (a signed copy can make a cell
reachable; the second person's diff is empty for an unchanged table and names every difference for a changed one) and that nothing leaks out of the drill:

* a table signed with a drill reference is treated as a DRAFT by `effective_table` (rows "stay unsigned");
* `share_gate("partner_share", ...)` refuses while any table or criteria record that needs a person is not signed or assessed by a real reference, and
  names how many rows wait. The refusal follows the pattern of the translation package, which refuses a partner-share dossier over unsigned rows.
* the drill report is stamped `drill_only: true` and `use_state: unsigned`.

With `sb9_d2_second_person=False` the second-person step is skipped and the report says so.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from genoarch_target.models import ExpressionIn
from genoarch_target.s9b_reach import ReachRuleTable, build_reach_map

from .settings import DEFAULT_SETTINGS, DecisionSettings, assumptions

DRILL_PREFIX = "SYNTH-"
ROLE_9B = "expert_reviewer"  # OD-056
ROLE_9C = "geneticist"  # OD-055: "the OD-055 geneticist" (SB9 section 10, SB9-D2)
ROLE_DIFF = "second_person"  # SB9-D2
FIELDS = ("family", "tissues", "reach_class", "strength", "source_ref")
PROFILES = ("internal", "partner_share", "question")  # the three dossier profiles of the translation step


def is_drill_ref(ref: str | None) -> bool:
    """A reference that begins `SYNTH-` belongs to a drill; it is never a real person's sign-off."""
    return bool(ref) and str(ref).startswith(DRILL_PREFIX)


@dataclass(frozen=True)
class Signature:
    role: str
    ref: str
    date: str

    def __post_init__(self) -> None:
        dt.date.fromisoformat(self.date)


def table_diff(first: ReachRuleTable, second: ReachRuleTable) -> list[dict[str, Any]]:
    """The second person's diff: rows only in one table, and every field that differs for a row in both. Empty when the two tables agree."""
    a = {r.id: r for r in first.rows}
    b = {r.id: r for r in second.rows}
    out: list[dict[str, Any]] = [{"row": k, "change": "only_in_first"} for k in sorted(set(a) - set(b))]
    out += [{"row": k, "change": "only_in_second"} for k in sorted(set(b) - set(a))]
    for key in sorted(set(a) & set(b)):
        for name in FIELDS:
            left, right = getattr(a[key], name), getattr(b[key], name)
            if left != right:
                out.append({"row": key, "change": "field_differs", "field": name})
    return out


def signed_copy(table: ReachRuleTable, signature: Signature) -> ReachRuleTable:
    """A COPY of the table in state `signed` with the given signature. The original is untouched."""
    data = table.model_dump(by_alias=True)
    data.update({"state": "signed", "signed_on": signature.date, "reviewer_ref": signature.ref})
    return ReachRuleTable(**data)


def effective_table(table: ReachRuleTable | None) -> ReachRuleTable | None:
    """The table a run may use: a table signed with a drill reference becomes a draft (no date, no reviewer), so its rows stay unsigned."""
    if table is None or table.state != "signed" or not is_drill_ref(table.reviewer_ref):
        return table
    data = table.model_dump(by_alias=True)
    data.update({"state": "draft", "signed_on": None, "reviewer_ref": None})
    return ReachRuleTable(**data)


def _reachable(table: ReachRuleTable | None, probe: Mapping[str, Any]) -> int:
    expression = {k: ExpressionIn(**v) for k, v in probe.get("expression", {}).items()}
    block = build_reach_map(
        considered=probe["considered"], tissues=probe["tissues"], table=table, cds=probe.get("cds"), cap=probe.get("capacity"), expression=expression
    )
    return sum(1 for c in block["cells"] if c["verdict"] == "reachable")


def run_drill(
    table: ReachRuleTable,
    probe: Mapping[str, Any],
    reviewer: Signature,
    second: Signature | None,
    edited: ReachRuleTable | None = None,
    settings: DecisionSettings = DEFAULT_SETTINGS,
) -> dict[str, Any]:
    """Rehearse the sign-off. `probe` holds the engine inputs (`considered`, `tissues`, `cds`, `capacity`, `expression`). `edited` is a second person's
    version of the table (the same table when they changed nothing). Every reference must be a drill reference; a real-looking one is refused."""
    if not is_drill_ref(reviewer.ref) or (second is not None and not is_drill_ref(second.ref)):
        raise ValueError("a drill uses drill references only")
    if reviewer.role != ROLE_9B or (second is not None and second.role != ROLE_DIFF):
        raise ValueError("the drill roles are the reviewer and the second person")
    steps = [{"step": "draft_table", "reachable_cells": _reachable(table, probe)}]
    copy = signed_copy(table, reviewer)
    steps.append({"step": "drill_signed_copy", "reachable_cells": _reachable(copy, probe), "state": copy.state})
    diff: list[dict[str, Any]] | None
    if settings.sb9_d2_second_person:
        if second is None or second.ref == reviewer.ref:
            raise ValueError("the second person is another person than the reviewer")
        diff = table_diff(copy, edited if edited is not None else copy)
        steps.append({"step": "second_person_diff", "differences": len(diff)})
    else:
        diff = None
        steps.append({"step": "second_person_diff", "skipped": True})
    use = effective_table(copy)
    steps.append({"step": "effective_table", "state": use.state if use else None, "reachable_cells": _reachable(use, probe)})
    return {
        "block": "signoff_drill",
        "drill_only": True,
        "use_state": "unsigned",
        "steps": steps,
        "diff": diff,
        "assumptions": assumptions(settings, "SB9-D2", "OD-056"),
    }


def share_gate(
    profile: str,
    *,
    table: ReachRuleTable | None,
    criteria_state: str | None,
    settings: DecisionSettings = DEFAULT_SETTINGS,
) -> dict[str, Any]:
    """Whether a view of the 9b table and the 9c block may leave the internal profile. `partner_share` is refused while the table is not signed by a real
    reference, while no person has recorded the review (OD-056, default: not recorded) or while the criteria are not `assessed`; `internal` and `question`
    stay allowed and are labelled draft. The refusal counts rows, never names them. This package cannot check who signed: a signature is a field."""
    if profile not in PROFILES:
        raise ValueError("profile is internal, partner_share or question")
    use = effective_table(table)
    table_signed = use is not None and use.state == "signed"
    reviewed = settings.od_056_review_recorded  # OD-056 (A with C): until a person records the expert review, even a signed table is treated as unsigned
    criteria_waiting = criteria_state != "assessed"
    refused = profile == "partner_share" and (not table_signed or not reviewed or criteria_waiting)
    waiting = 0 if (table_signed and reviewed) else (len(table.rows) if table else 0)
    reason = None if not refused else ("unsigned_rows" if (not table_signed or criteria_waiting) else "review_not_recorded")
    return {
        "block": "share_gate",
        "profile": profile,
        "allowed": not refused,
        "labelled": "draft" if (not table_signed or not reviewed or criteria_waiting) else "signed",
        "reason": reason,
        "rows_waiting_for_a_person": waiting,
        "criteria_waiting_for_a_person": criteria_waiting,
        "resolves_with": ["owner_decision"] if refused else [],
        "message": (
            "Not shared: rows still wait for a named reviewer's signature, so this view stays internal. Research use only; not a treatment recommendation."
            if refused
            else None
        ),
        "assumptions": assumptions(settings, "SB9-D2", "OD-056"),
    }


def unsigned_rows(tables: Sequence[ReachRuleTable]) -> int:
    """How many rows sit in tables that a person has not signed (drill signatures do not count)."""
    return sum(len(t.rows) for t in tables if (effective_table(t) or t).state != "signed")


__all__ = [
    "DRILL_PREFIX",
    "ROLE_9B",
    "ROLE_9C",
    "ROLE_DIFF",
    "Signature",
    "effective_table",
    "is_drill_ref",
    "run_drill",
    "share_gate",
    "signed_copy",
    "table_diff",
    "unsigned_rows",
]
