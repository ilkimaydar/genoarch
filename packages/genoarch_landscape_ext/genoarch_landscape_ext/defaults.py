"""Owner decisions that this package builds under the spec's recommended default, and the labels that say so (brief item 9 of the R13 wave).

Every output, README row and report row that depends on one of these settings carries a label record with the text DEFAULT_ASSUMED, the decision id of the
spec (section 10, `D-S21-n`) and the register id of the decision pack (`OD-nnn`). The choice sits in `Settings`; a value other than the default changes the
output (tests) and the label then says OVERRIDDEN instead, so a default is never mistaken for a decision the owner took.

The recommended values come from `DEC01_decision_pack.md` (rows OD-086, OD-087, OD-088, OD-089) and from the spec itself (section 3, 4.7, 4.8, 7).
Nothing here is an owner decision: DEFAULT_ASSUMED means the owner has not decided.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, Mapping, Optional

from genoarch_landscape import epidemiology, maturity
from genoarch_landscape.models import LandscapeParams
from genoarch_landscape.registry import build_registry

DEFAULT_ASSUMED = "DEFAULT_ASSUMED"
OVERRIDDEN = "OVERRIDDEN"

# Decisions that the R12 package applies, built there without a label (finding VER23-006). One named constant per decision holds the recommended value.
RECOMMENDED_NODES = ("addressable_population", "indication_landscape")  # D-S21-1: two registry nodes (spec section 1), as `StageRegistry.names()` lists them
RECOMMENDED_CLASS_C_SOURCE = False  # D-S21-3: no class C source is used, so `LandscapeParams.drugcentral` stays False
RECOMMENDED_STRATA_THRESHOLDS = {"pubs_min": 5, "discordance_ratio": 5}  # D-S21-6: the spec author's own picks (K1 needs 5 hits; a ratio beyond 5 is flagged)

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


# ---- decisions applied inside the R12 package (finding VER23-006) -----------------------------------------------------------------------------------
@dataclass(frozen=True)
class AppliedDecision:
    """An owner decision that `genoarch_landscape` applies with its own constant: its ids, what it names, the recommended value and where it is applied.

    It is not a `Settings` field: the R12 engine keeps its own constants (PATCH_NOTES), so a setting here could not change what the engine does."""

    decision_id: str
    register_id: str
    setting: str
    recommended: Any
    meaning: str
    applied_in: str
    source: str


APPLIED_DECISIONS: dict[str, AppliedDecision] = {
    "D-S21-1": AppliedDecision(
        "D-S21-1",
        "OD-044;OD-050",
        "node_placement",
        list(RECOMMENDED_NODES),
        "Step 21 is registered as two nodes, the landscape and the addressable population, because the second one waits for Step 9.",
        "genoarch_landscape.registry.build_registry",
        "S21 section 10 (D-S21-1); DEC01_decision_map rows OD-044 and OD-050 both name it (which one decides is UNVERIFIED)",
    ),
    "D-S21-3": AppliedDecision(
        "D-S21-3",
        "OD-017",
        "class_c_source",
        RECOMMENDED_CLASS_C_SOURCE,
        "No class C source is used: the DrugCentral route is not requested unless the caller sets the parameter, and then it is not assessed (licence).",
        "genoarch_landscape.models.LandscapeParams.drugcentral",
        "S21 section 10 (D-S21-3); DEC01_decision_map row OD-017",
    ),
    "D-S21-6": AppliedDecision(
        "D-S21-6",
        "OD-089",
        "strata_thresholds",
        dict(RECOMMENDED_STRATA_THRESHOLDS),
        "K1 needs at least 5 PubMed hits and a literature-count ratio beyond 5 is flagged; both are the spec author's own picks until a reviewer checks them.",
        "genoarch_landscape.maturity.PUBS_MIN and genoarch_landscape.epidemiology.DISCORDANCE_RATIO",
        "S21 section 4.3 and 4.6 (D-S21-6); DEC01_decision_map row OD-089",
    ),
}


def _plain(value: Any) -> Any:
    """A JSON-shaped copy: tuples become lists, dictionaries are sorted by key."""
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    if isinstance(value, dict):
        return {key: _plain(value[key]) for key in sorted(value)}
    return value


def applied_values() -> dict[str, Any]:
    """What the R12 package holds now for each applied decision, read at call time (a changed constant there shows up here)."""
    return {
        "D-S21-1": sorted(build_registry(lambda _: None, lambda _: None).names()),
        "D-S21-3": LandscapeParams().drugcentral,
        "D-S21-6": {"discordance_ratio": epidemiology.DISCORDANCE_RATIO, "pubs_min": maturity.PUBS_MIN},
    }


def applied_labels(observed: Optional[Mapping[str, Any]] = None) -> list[dict[str, Any]]:
    """Label records for D-S21-1, D-S21-3 and D-S21-6, in that order: DEFAULT_ASSUMED while the R12 package holds the recommended value, OVERRIDDEN otherwise.

    `observed` replaces what is read from the R12 package for the decisions it names (a caller that ran the engine with another value says so here); an
    unknown decision id is refused without echoing it."""
    given = dict(observed or {})
    if set(given) - set(APPLIED_DECISIONS):
        raise ValueError("observed names a decision that is not an applied decision")
    values = {**applied_values(), **given}
    records = []
    for decision in APPLIED_DECISIONS.values():
        value = _plain(values[decision.decision_id])
        records.append(
            {
                "label": DEFAULT_ASSUMED if value == decision.recommended else OVERRIDDEN,
                "decision_id": decision.decision_id,
                "register_id": decision.register_id,
                "setting": decision.setting,
                "value": value,
                "recommended": decision.recommended,
                "applied_in": decision.applied_in,
            }
        )
    return records


def value_text(value: Any) -> str:
    """One line form of a label value: a list joined by plus signs, a dictionary as key:value pairs, anything else as it prints."""
    if isinstance(value, list):
        return "+".join(str(item) for item in value)
    if isinstance(value, dict):
        return ",".join(f"{key}:{value[key]}" for key in sorted(value))
    return str(value)
