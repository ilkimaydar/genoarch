"""F6a, the dispatch checks that run before any stage starts (SX1 section 4, task SX1-14).

Order (SX1 section 4): the request and the policy agree on the as-of date; every required resource has a held release that the as-of rule accepts (SF5:
nothing is substituted); every requested stage can take the policy's error budget. One refusal stops the run and nothing partial starts. The same policy
always gives the same refusal, whatever the order its lists were written in: resources are checked in id order.

The held releases come from `genoarch_resources`: `release_dates` accepts dates, ISO date strings or `Resource` rows, and `register_holdings` reads the
rows of a series from a `Register`. The as-of rule itself (`qualifies`) is `genoarch_resources.asof`'s, imported. `allow_approximate` is hashed and passed
through but not acted on: SF5's approximate resolution is not a package (the F5 resolver is a stub in the SX1 reference model too).

Exclusions are reported, not enforced here: `excluded_stages` names the stages that lose a resource, for the header (SX1 check F6A-4.04). Carry-forward is
a flag the dispatch hands on; acting on it is the runner's job (OD-042, still unanswered; `genoarch_dag` treats abstention as terminal everywhere).
"""
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from genoarch_resources.asof import qualifies

from .budget import Binding, check_alpha
from .policy import RunPolicy
from .texts import render

Holdings = Mapping[str, Sequence[Any]]
RESOLVES_ASOF_A = ("choose_later_asof", "supply_archived_copy")
RESOLVES_ASOF_B = ("supply_archived_copy",)  # the closed list has no entry for "use a resource that keeps dates"; this is the nearest (UNVERIFIED)


@dataclass(frozen=True)
class Refusal:
    """One refusal: a code, its fixed text and the closed `resolves_with` kinds that would clear it. Nothing was run."""

    code: str
    text: str
    resolves_with: Tuple[str, ...] = ()
    stage: Optional[str] = None


@dataclass(frozen=True)
class DispatchContext:
    """What the checks need: held releases, the budget bindings, the calibration group sizes, the case's group per stage, and the free-alpha switch."""

    holdings: Holdings = field(default_factory=dict)
    bindings: Mapping[str, Binding] = field(default_factory=dict)
    calibration_sets: Mapping[str, Mapping[str, int]] = field(default_factory=dict)
    strata: Mapping[str, Optional[str]] = field(default_factory=dict)
    free_alpha: bool = False
    stage_needs: Mapping[str, Sequence[str]] = field(default_factory=dict)
    resource_classes: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class DispatchResult:
    """`refusal` is None when the run may start; then `started` lists the stages in the order given. The other fields feed the run header."""

    refusal: Optional[Refusal]
    started: Tuple[str, ...]
    excluded_stages: Mapping[str, Tuple[str, ...]] = field(default_factory=dict)
    budget_not_applicable: Tuple[str, ...] = ()
    carry_forward: bool = False


def release_dates(entries: Iterable[Any]) -> List[Optional[date]]:
    """Dates of held releases from `date` objects, `YYYY-MM-DD` strings or `Resource` rows (`release_date`); a row without a date gives None."""
    dates: List[Optional[date]] = []
    for entry in entries:
        if isinstance(entry, date):
            dates.append(entry)
        elif isinstance(entry, str):
            dates.append(date.fromisoformat(entry))
        else:
            dates.append(getattr(entry, "release_date", None))
    return dates


def register_holdings(register: Any, series_by_resource: Mapping[str, str]) -> Dict[str, List[Any]]:
    """Held releases per policy resource id, read from a `genoarch_resources.Register` (`register.releases(series)`), given which series each id names."""
    return {resource_id: list(register.releases(series)) for resource_id, series in series_by_resource.items()}


def resolve_asof(policy: RunPolicy, holdings: Holdings) -> Optional[Refusal]:
    """None when every required resource has a held release the as-of rule accepts; else the first refusal (ASOF_NO_SNAPSHOT) in resource-id order."""
    block = policy.asof
    if block is None:
        return None
    rule_text = "on or before" if block.rule == "on_or_before" else "before"
    for item in sorted(block.resources, key=lambda r: r.resource_id):
        if not item.required:
            continue
        dates = release_dates(holdings.get(item.resource_id, ()))
        if any(d is not None and qualifies(d, block.as_date, block.rule) for d in dates):
            continue
        dated = sorted(d for d in dates if d is not None)
        slots = {"date": block.knowledge_asof, "resource": item.resource_id, "rule_text": rule_text}
        if dated:
            return Refusal("ASOF_NO_SNAPSHOT", render("ASOF_NO_SNAPSHOT_A", earliest=dated[0].isoformat(), **slots), RESOLVES_ASOF_A)
        return Refusal("ASOF_NO_SNAPSHOT", render("ASOF_NO_SNAPSHOT_B", **slots), RESOLVES_ASOF_B)
    return None


def _field(request: Any, name: str) -> Any:
    return request.get(name) if isinstance(request, Mapping) else getattr(request, name, None)


def check_request(policy: RunPolicy, request: Any) -> Optional[Refusal]:
    """The request must carry this policy's hash (when it carries one) and the policy's as-of date (or none, when the policy has none)."""
    named = _field(request, "profile_hash")
    if named is not None and named != policy.policy_hash:
        return Refusal("POLICY_HASH_MISMATCH", render("POLICY_HASH_MISMATCH"))
    if _field(request, "knowledge_asof") != policy.knowledge_asof:
        return Refusal("POLICY_ASOF_MISMATCH", render("POLICY_ASOF_MISMATCH"))
    return None


def excluded_resource_ids(policy: RunPolicy, resource_classes: Mapping[str, str]) -> Tuple[str, ...]:
    """Ids the policy leaves out: the listed ids plus every resource whose platform class letter is in `licence_classes` (class letters from the register)."""
    ids = set(policy.exclude.resource_ids)
    classes = set(policy.exclude.licence_classes)
    ids.update(resource_id for resource_id, letter in resource_classes.items() if letter in classes)
    return tuple(sorted(ids))


def excluded_stages(
    policy: RunPolicy, stage_needs: Mapping[str, Sequence[str]], resource_classes: Optional[Mapping[str, str]] = None
) -> Dict[str, Tuple[str, ...]]:
    """`{stage: (excluded resources it needs)}` for the stages that lose a resource under the policy's exclusions."""
    excluded = set(excluded_resource_ids(policy, resource_classes or {}))
    lost = {stage: tuple(sorted(excluded.intersection(needs))) for stage, needs in stage_needs.items()}
    return {stage: ids for stage, ids in sorted(lost.items()) if ids}


def dispatch(policy: RunPolicy, request: Any, stages: Sequence[str], context: DispatchContext) -> DispatchResult:
    """Run every check before any stage starts. One refusal stops the whole run: `started` is empty and nothing partial is begun."""
    refusal = check_request(policy, request) or resolve_asof(policy, context.holdings)
    not_applicable: List[str] = []
    if refusal is None:
        for stage in stages:
            result = check_alpha(policy, stage, context.bindings, context.calibration_sets, context.strata.get(stage), context.free_alpha)
            if not result.ok:
                refusal = Refusal(result.code or "POLICY_ALPHA_UNAVAILABLE", result.text or "", result.resolves_with, stage)
                break
            if result.not_applicable:
                not_applicable.append(stage)
    if refusal is not None:
        return DispatchResult(refusal=refusal, started=(), carry_forward=policy.carry_forward)
    return DispatchResult(
        refusal=None,
        started=tuple(stages),
        excluded_stages=excluded_stages(policy, context.stage_needs, context.resource_classes),
        budget_not_applicable=tuple(not_applicable),
        carry_forward=policy.carry_forward,
    )


def class_letters(register: Any, resource_ids: Iterable[str]) -> Dict[str, str]:
    """Platform class letters (A, B, C, D, U) of register rows, for `licence_classes` exclusions; an id with no row is class U (fails closed)."""
    letters: Dict[str, str] = {}
    for resource_id in resource_ids:
        row = register.get(resource_id)
        letters[resource_id] = row.licence_class.platform_class if row is not None else "U"
    return letters


__all__ = [
    "DispatchContext", "DispatchResult", "Refusal", "check_request", "class_letters", "dispatch", "excluded_resource_ids", "excluded_stages",
    "register_holdings", "release_dates", "resolve_asof",
]
