"""Intake and S02 facts as the inputs of S01, S03 and S16 (IFC01-S01UNIV, -S03ANC, -X_S19S03, -S03PERMITS, -S16PERMITS; IFC04 theme TH17; finding VER12-008).

* `s01_universe`: the S19 universe list as the one word S01 takes.
* `ancestry_for_s03`: the S19 ancestry status (and, when the caller has them, group weights) as the S03 `ancestry` input.
* `permit_gate`: drops the S03 model families that the S02 permits do not allow, and says which and why; `permit_allows` is the same rule for one permit.

Each function maps between words that two shipped packages already use. A fact that has no word on the other side is refused (no widening, no default).
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Optional

from .errors import HandoffRefused
from .settings import DEFAULT_PERMIT_POLICY, PermitPolicy, assumed_label

# S19 universe list (genoarch_schema CaseSpec.universe, sorted and unique) to the S01 word (S01 section 2: "all" or "omim"; IFC01-S01UNIV).
_UNIVERSE = {("OMIM",): "omim", ("DECIPHER", "OMIM", "ORPHA"): "all"}
_ANCESTRY_SOURCE = {"DECLARED_SELF": "self", "NOT_DECLARED": "unknown", "DECLINED": "unknown"}


def s01_universe(universe: Sequence[str]) -> str:
    """`omim` for `["OMIM"]` and `all` for the three-source default; any other list is refused (`UNIVERSE_NOT_SUPPORTED`): S01 has no word for it, and mapping
    it to `all` would widen what the family asked for."""
    if not isinstance(universe, (list, tuple)) or tuple(sorted(set(universe))) not in _UNIVERSE or len(set(universe)) != len(universe):
        raise HandoffRefused("UNIVERSE_NOT_SUPPORTED")
    return _UNIVERSE[tuple(sorted(universe))]


def _weights(raw: Any) -> dict[str, float]:
    if raw is None:
        return {}
    if not isinstance(raw, Mapping) or any(isinstance(w, bool) or not isinstance(w, (int, float)) or not 0.0 <= w <= 1.0 for w in raw.values()):
        raise HandoffRefused("ANCESTRY_GROUPS_NOT_SUPPLIED", cause="weights")
    return {str(name): float(w) for name, w in sorted(raw.items())}


def ancestry_for_s03(
    status: str, *, weights: Optional[Mapping[str, float]] = None, proximity: Optional[Mapping[str, float]] = None,
    proximity_groups: Optional[Mapping[str, str]] = None,
) -> dict[str, Any]:
    """The `ancestry` input of S03 (`{source, weights}`) for an S19 `ancestry_status`.

    * `DECLARED_SELF`: source `self`, with the group weights the person gave (`weights`), or none.
    * `NOT_DECLARED` and `DECLINED`: source `unknown`, no weights (S03 takes its undeclared-ancestry path).
    * `DECLARED_FROM_LAB`: refused (`ANCESTRY_STATUS_OWNER_DECISION`); S03 has no word for it, and reading it as `self` or `inferred` is the owner's call.
    * S02 proximity labels (`proximity`, label to weight) become source `inferred` only through `proximity_groups` (label to gnomAD group); no table is shipped,
      because none was read, so without one the call is refused (`ANCESTRY_GROUPS_NOT_SUPPLIED`).
    """
    if proximity is not None:
        if not proximity_groups or any(label not in proximity_groups for label in proximity):
            raise HandoffRefused("ANCESTRY_GROUPS_NOT_SUPPLIED")
        merged: dict[str, float] = {}
        for label, weight in sorted(proximity.items()):
            merged[proximity_groups[label]] = merged.get(proximity_groups[label], 0.0) + float(weight)
        return {"source": "inferred", "weights": _weights(merged)}
    if status == "DECLARED_FROM_LAB":
        raise HandoffRefused("ANCESTRY_STATUS_OWNER_DECISION")
    if status not in _ANCESTRY_SOURCE:
        raise HandoffRefused("ANCESTRY_STATUS_OWNER_DECISION", cause="status")
    return {"source": _ANCESTRY_SOURCE[status], "weights": _weights(weights) if status == "DECLARED_SELF" else {}}


# ---- S02 permits -----------------------------------------------------------------------------------------------------------------


def _permits(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, Mapping):
        raise HandoffRefused("PERMIT_TABLE_INVALID")
    for value in raw.values():
        if not (value is True or value is False or value == "n/a"):
            raise HandoffRefused("PERMIT_TABLE_INVALID")
    return dict(raw)


def permit_allows(permits: Any, name: str, policy: PermitPolicy = DEFAULT_PERMIT_POLICY) -> bool:
    """Whether the S02 permit `name` lets an analysis run. `true` allows; `false` does not; "n/a" does not under `policy.drop_when == "not_true"` (the default)
    and does under `"false_only"`; a permit the object does not list is not `true`, so it does not allow under `policy.when_missing == "drop"` (the default) and
    does under `"keep"`. S16 uses this for `segregation` (VER12-008)."""
    table = _permits(permits)
    if name not in table:
        return policy.when_missing == "keep"
    value = table[name]
    return value is True or (value == "n/a" and policy.drop_when == "false_only")


@dataclass(frozen=True)
class PermitResult:
    """`models` is the S03 `models` object with the families dropped that a permit does not allow; `dropped` lists (family, permit) for each; `notes` words;
    `default_assumed` names the pick that shaped `dropped` (TH17, label DEFAULT_ASSUMED), also when nothing was dropped (finding VER18-010)."""

    models: dict[str, list[Any]]
    dropped: tuple[tuple[str, str], ...]
    notes: tuple[str, ...]
    default_assumed: tuple[str, ...] = ()


def permit_gate(models: Mapping[str, Sequence[Any]], permits: Any, policy: PermitPolicy = DEFAULT_PERMIT_POLICY) -> PermitResult:
    """The S03 `models` object without the families whose S02 permit is not granted (IFC01-S03PERMITS; DEFAULT_ASSUMED, decision TH17).

    The pairs are `policy.family_permit` (de_novo with denovo, ar_hom and ar_comp_het with recessive, mt with mito); families without a pair are kept. A family
    with no entries is dropped and listed too, so the report says what the gate did. The function never adds a family or an entry.
    """
    table = _permits(permits)
    pairs = dict(policy.family_permit)
    kept: dict[str, list[Any]] = {}
    dropped: list[tuple[str, str]] = []
    notes: set[str] = set()
    for family, entries in models.items():
        permit = pairs.get(family)
        if permit is None:
            kept[family] = list(entries)
            continue
        if permit not in table:
            notes.add("PERMIT_MISSING")
        if permit_allows(table, permit, policy):
            kept[family] = list(entries)
        else:
            dropped.append((family, permit))
    return PermitResult(kept, tuple(sorted(dropped)), tuple(sorted(notes)), (assumed_label(policy),))


__all__ = ["PermitResult", "ancestry_for_s03", "permit_allows", "permit_gate", "s01_universe"]
