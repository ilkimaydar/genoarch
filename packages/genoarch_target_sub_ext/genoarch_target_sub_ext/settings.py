"""The owner decisions this package builds under, in one place (R13 brief item 9).

Every task in this package was left out of the R12 wave because the spec flags it OWNER or LICENCE. Each is built here under the spec's recommended
default. The default of every decision sits in `DecisionSettings`; every output block this package writes carries `assumptions`, a list of
`{"label": "DEFAULT_ASSUMED", "decision": <id>, "choice": <value>}` items, one per decision the block depends on. When a caller passes another value the
label reads `CALLER_CHOICE` instead, so a block never claims a default it did not use. The tests flip each value once and show that the output changes.

Sources of the defaults (all read in this session): SB9 section 10 (SB9-D1 to SB9-D5 and the list of existing decisions), the decision map of the
planning folder (OD-013, OD-018, OD-031, OD-055, OD-056 recommended options; OD-002 and OD-014 from the first decision map), SB9 section 4 (OD-014 (a)
and (b)). The decision "S09-contract" has no number in SB9 section 10 (flag text "OWNER S09 contract"); its default is the resolution proposed in the
SB9 conflicts table, first row. None of these decisions is answered by a person yet: a default here is an assumption, not an approval.
"""

from __future__ import annotations

from dataclasses import dataclass, fields, replace
from typing import Any

SYNTHETIC_NOTICE = "SYNTHETIC, not a real person"
NOTICE = "Research use only; not a treatment recommendation."
DEFAULT_LABEL = "DEFAULT_ASSUMED"
CHOICE_LABEL = "CALLER_CHOICE"

# decision id -> (settings field, default value, other values this package understands, meaning of the default)
DECISIONS: dict[str, tuple[str, Any, tuple[Any, ...], str]] = {
    "S09-contract": ("s09_contract", "adopt", ("keep",), "adopt the SB9 conflicts-table proposal: three input keys, two validity codes, a closed action list"),
    "OD-002": ("od_002", "a", ("persist",), "values derived from class D data stay request-scoped and are never persisted"),
    "OD-013": ("od_013_review_recorded", False, (True,), "no attorney review of the wording is recorded, so every text is labelled unreviewed"),
    "OD-014": ("od_014", "a", ("b",), "class mode only; variant mode needs option (b) and a per-run confirmation"),
    "OD-018": ("od_018", "a", ("b",), "gnomAD is treated as class C until a person reads its terms; nothing derived is stored"),
    "OD-031": ("od_031", "a", ("c",), "a source whose terms are unread is class D and request-scoped (option c would refuse it)"),
    "OD-055": ("od_055_review_recorded", False, (True,), "no geneticist read is recorded, so reader-facing wording is labelled unreviewed"),
    "OD-056": ("od_056_review_recorded", False, (True,), "no expert review of the rule tables is recorded, so tables stay labelled draft"),
    "SB9-D1": ("sb9_d1_table_consumes", False, (True,), "the S09 modality table does not consume the 9a HI and TS states; warnings only"),
    "SB9-D2": ("sb9_d2_second_person", True, (False,), "the 9b reviewer signs 9b, the 9c geneticist signs 9c and a second person diffs both"),
    "SB9-D3": ("sb9_d3_hold_override", False, (True,), "a researcher cannot override a validity hold at this release"),
    "SB9-D4": ("sb9_d4_mave_depth", "count_and_score", ("count_only",), "MAVE count and score lookup; `used` stays false until semantics and CC0 are recorded"),
    "SB9-D5": ("sb9_d5_external_view", "category_and_ids", ("own_words",), "external views show category and ids only; own-words text stays internal"),
}


@dataclass(frozen=True)
class DecisionSettings:
    """One field per decision. The defaults are the specs' recommended defaults (`DECISIONS` holds the meaning of each)."""

    s09_contract: str = "adopt"
    od_002: str = "a"
    od_013_review_recorded: bool = False
    od_014: str = "a"
    od_018: str = "a"
    od_031: str = "a"
    od_055_review_recorded: bool = False
    od_056_review_recorded: bool = False
    sb9_d1_table_consumes: bool = False
    sb9_d2_second_person: bool = True
    sb9_d3_hold_override: bool = False
    sb9_d4_mave_depth: str = "count_and_score"
    sb9_d5_external_view: str = "category_and_ids"

    def with_values(self, **changes: Any) -> "DecisionSettings":
        """A copy with some fields changed (a caller's choice). Unknown names and values the package does not understand are refused."""
        known = {f.name for f in fields(self)}
        for name, value in changes.items():
            if name not in known:
                raise ValueError("unknown setting name")
            allowed = {DECISIONS[d][1:3] for d in DECISIONS if DECISIONS[d][0] == name}
            default, others = next(iter(allowed))
            if value != default and value not in others:
                raise ValueError(f"setting {name} does not understand that value")
        return replace(self, **changes)


DEFAULT_SETTINGS = DecisionSettings()


def decision_value(settings: DecisionSettings, decision_id: str) -> Any:
    """The value of one decision in the settings."""
    return getattr(settings, DECISIONS[decision_id][0])


def is_default(settings: DecisionSettings, decision_id: str) -> bool:
    """True when the decision still has the spec's recommended default."""
    return decision_value(settings, decision_id) == DECISIONS[decision_id][1]


def assumptions(settings: DecisionSettings, *decision_ids: str) -> list[dict[str, Any]]:
    """The `assumptions` list of an output block: DEFAULT_ASSUMED per decision at its default, CALLER_CHOICE where the caller changed it."""
    return [
        {
            "label": DEFAULT_LABEL if is_default(settings, d) else CHOICE_LABEL,
            "decision": d,
            "choice": decision_value(settings, d),
            "meaning": DECISIONS[d][3] if is_default(settings, d) else "a value chosen by the caller; no person is recorded as having decided it",
        }
        for d in decision_ids
    ]


def wording_state(settings: DecisionSettings, decision_id: str) -> str:
    """`unreviewed` until a person's review is recorded for OD-013, OD-055 or OD-056 (the interim label the decision map names); never `approved`."""
    return "review_recorded" if decision_value(settings, decision_id) is True else "unreviewed"


__all__ = [
    "CHOICE_LABEL",
    "DECISIONS",
    "DEFAULT_LABEL",
    "DEFAULT_SETTINGS",
    "NOTICE",
    "SYNTHETIC_NOTICE",
    "DecisionSettings",
    "assumptions",
    "decision_value",
    "is_default",
    "wording_state",
]
