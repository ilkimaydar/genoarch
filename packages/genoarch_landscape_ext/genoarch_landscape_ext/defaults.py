"""Owner decisions that this package builds under the spec's recommended default, and the labels that say so (brief item 9 of the R13 wave).

Every output, README row and report row that depends on one of these settings carries a label record with the text DEFAULT_ASSUMED, the decision id of the
spec (section 10, `D-S21-n`) and the register id of the decision pack (`OD-nnn`). The choice sits in `Settings`; a value other than the default changes the
output (tests) and the label then says OVERRIDDEN instead, so a default is never mistaken for a decision the owner took.

The recommended values come from `DEC01_decision_pack.md` (rows OD-086, OD-087, OD-088, OD-089) and from the spec itself (section 3, 4.7, 4.8, 7).
Nothing here is an owner decision: DEFAULT_ASSUMED means the owner has not decided.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

DEFAULT_ASSUMED = "DEFAULT_ASSUMED"
OVERRIDDEN = "OVERRIDDEN"

STOP_MODES = ("soft", "hard")  # OD-086: (a) soft stop, (b) hard stop with researcher acknowledgement
OOPD_ACQUISITIONS = (
    "manual_export",
    "scripted_after_terms_read",
    "ask_fda",
)  # OD-087: (a) manual export until terms are read, (b) scripted, (c) ask the agency
SEED_POLICIES = ("static_dated_table", "maintained_feed", "drop_seed")  # OD-088: (a) static dated table, (b) maintained feed, (c) drop the seed


@dataclass(frozen=True)
class AssumedDecision:
    """One owner decision: its ids, the setting it controls, the recommended value and where that recommendation is written."""

    decision_id: str
    register_id: str
    setting: str
    default: Any
    meaning: str
    alternatives: tuple[Any, ...]
    source: str


DECISIONS: dict[str, AssumedDecision] = {
    "D-S21-2": AssumedDecision(
        "D-S21-2",
        "OD-086",
        "stop_mode",
        "soft",
        "A banner is shown and Step 9 still runs when the disease mapping is ambiguous or absent.",
        ("hard",),
        "DEC01_decision_pack OD-086 (a); spec 4.7",
    ),
    "D-S21-4": AssumedDecision(
        "D-S21-4",
        "OD-087",
        "oopd_acquisition",
        "manual_export",
        "A person exports the designation list by hand until its terms are read; nothing is fetched by script (a request to the agency may run in parallel).",
        ("scripted_after_terms_read", "ask_fda"),
        "DEC01_decision_pack OD-087 (a) with (c) in parallel; spec 3 and 7",
    ),
    "D-S21-5": AssumedDecision(
        "D-S21-5",
        "OD-088",
        "seed_policy",
        "static_dated_table",
        "The treatable seed is a static table, dated to the end of its literature search and flagged on every row; the owner confirms the licence.",
        ("maintained_feed", "drop_seed"),
        "DEC01_decision_pack OD-088 (a), (b) optional; spec 3, 4.5 and 6",
    ),
    "D-S21-7": AssumedDecision(
        "D-S21-7",
        "OD-089",
        "cluster_max",
        9,
        "A count up to 2 is individualized, 3 to 9 cluster, 10 or more broader; the cut-offs are the spec author's own picks until a reviewer checks them.",
        (),
        "DEC01_decision_pack OD-089 (a); spec 4.8",
    ),
}


@dataclass(frozen=True)
class Settings:
    """The settings object of this package. Defaults are the recommended values (DEFAULT_ASSUMED); any other value is validated and labelled OVERRIDDEN."""

    stop_mode: str = "soft"
    oopd_acquisition: str = "manual_export"
    seed_policy: str = "static_dated_table"
    individualized_max: int = 2
    cluster_max: int = 9

    def __post_init__(self) -> None:
        for name, allowed in (("stop_mode", STOP_MODES), ("oopd_acquisition", OOPD_ACQUISITIONS), ("seed_policy", SEED_POLICIES)):
            if getattr(self, name) not in allowed:
                raise ValueError(f"{name} must be one of {allowed}")
        for name in ("individualized_max", "cluster_max"):
            if not isinstance(getattr(self, name), int) or isinstance(getattr(self, name), bool) or getattr(self, name) < 0:
                raise ValueError(f"{name} must be a non-negative integer")
        if self.cluster_max <= self.individualized_max:
            raise ValueError("cluster_max must be larger than individualized_max")

    def with_values(self, **values: Any) -> "Settings":
        """A copy with other values (validated again)."""
        return replace(self, **values)

    def label(self, decision_id: str) -> dict[str, Any]:
        """The label record for one decision: DEFAULT_ASSUMED while the setting holds the recommended value, OVERRIDDEN otherwise."""
        decision = DECISIONS[decision_id]
        value = getattr(self, decision.setting)
        return {
            "label": DEFAULT_ASSUMED if value == decision.default else OVERRIDDEN,
            "decision_id": decision.decision_id,
            "register_id": decision.register_id,
            "setting": decision.setting,
            "value": value,
            "recommended": decision.default,
        }

    def labels(self, *decision_ids: str) -> list[dict[str, Any]]:
        """Label records in the order given (all decisions when none is named)."""
        return [self.label(d) for d in (decision_ids or tuple(DECISIONS))]
