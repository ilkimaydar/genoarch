"""The reanalysis watch: dated pins, the dirty set, the look budget and the alert policy.

S08 sections 4.3, 4.6, 5 and 6; backlog tasks 7, 8 and 10, offline parts.

NOT BUILT here: fetching releases (the release watcher runs on a scheduler and calls services; task 7 needs the network), the public delta feed and the
hosted gene-to-case index (task 8, owner decision D-S08-2), the notice delivery (task 10, owner: email provider and data-processing terms). This
module holds the pure rules: which pin stands on a day, which stages a change makes dirty, how many looks are left and at what level, and when an
alert is raised or withheld. Every function takes its dates and inputs as arguments; none reads a clock.

Integration shim: whether a changed answer passes the calibrated decision rule at the per-look level is S05's call (S05 has no package yet); it arrives
as the argument `rule_passed`. S08 recalibrates no score (section 4.6).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Set, Tuple

from .common import RoutingError, envelope, make_abstention, seal
from .contract import PinRecord

HOSTED_NEEDS_OWNER = "hosted watch needs owner decision D-S08-2 (A9 recommends process-and-discard)"


def _day(value: Any) -> Optional[date]:
    if value is None or value == "":
        return None
    return value if isinstance(value, date) else date.fromisoformat(str(value))


def pins_as_of(pins: Sequence[Mapping[str, Any]], resources: Sequence[str], asof: date) -> Tuple[List[Dict[str, Any]], List[str]]:
    """For each resource in the dependency closure, the newest pin with `published_at` on or before `asof` (S08 section 6).

    Returns `(selected, undatable)`. A resource is undatable, and named, when no pin of it has a release date at all, or none is on or before `asof`;
    an undatable resource is refused, never guessed. Of two pins with the same date the larger `pin_id` stands (IMP29 pick). An `observed` pin has its
    observation date as `published_at`, so it is invisible before that date (S08 section 7).
    """
    selected: List[Dict[str, Any]] = []
    undatable: List[str] = []
    for resource in sorted(set(resources)):
        dated = [p for p in pins if p["resource"] == resource and _day(p.get("published_at")) is not None and _day(p["published_at"]) <= asof]
        if not dated:
            undatable.append(resource)
            continue
        selected.append(dict(max(dated, key=lambda p: (_day(p["published_at"]), p["pin_id"]))))
    return selected, undatable


def asof_output(pins: Sequence[Mapping[str, Any]], resources: Sequence[str], asof: date, *, cascade_status: str = "ABSTAINED") -> Dict[str, Any]:
    """The as-of pin set as a sealed output: ANSWERED with the pins, or DENIED `undatable_resource` naming how many resources could not be dated."""
    selected, undatable = pins_as_of(pins, resources, asof)
    if undatable:
        return seal(
            envelope(
                "DENIED",
                cascade_status=cascade_status,
                abstention=make_abstention("undatable_resource", {"undatable": len(undatable)}),
                pins=[],
                knowledge_asof=asof.isoformat(),
            )
        )
    return seal(envelope("ANSWERED", cascade_status=cascade_status, pins=selected, knowledge_asof=asof.isoformat()))


def diff_pins(stored: Sequence[Mapping[str, Any]], current: Sequence[Mapping[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    """Compare stored and current pins by resource: `changed` (a different pin), `added` and `removed`. Detection by comparison makes a catch-up idempotent
    after missed cron ticks (S08 section 7): running it twice on the same inputs gives the same answer."""
    before = {p["resource"]: p for p in stored}
    after = {p["resource"]: p for p in current}
    changed = [
        {"resource": r, "from_pin": before[r]["pin_id"], "to_pin": after[r]["pin_id"], "published_at": str(after[r]["published_at"])}
        for r in sorted(before.keys() & after.keys())
        if before[r]["pin_id"] != after[r]["pin_id"]
    ]
    return {
        "changed": changed,
        "added": [dict(after[r]) for r in sorted(after.keys() - before.keys())],
        "removed": [dict(before[r]) for r in sorted(before.keys() - after.keys())],
    }


def dirty_stages(
    stage_resources: Mapping[str, Sequence[str]], changed_resources: Iterable[str], upstream: Optional[Mapping[str, Sequence[str]]] = None
) -> List[str]:
    """A change dirties a stage whose `resources` intersect it, or whose upstream stage is dirty (S08 section 4.3). Returns the dirty stages, sorted.

    `stage_resources` maps a stage to the resources in its dependency closure; `upstream` maps a stage to the stages it reads from.
    """
    changed = set(changed_resources)
    dirty: Set[str] = {stage for stage, resources in stage_resources.items() if changed & set(resources)}
    upstream = upstream or {}
    grew = True
    while grew:
        grew = False
        for stage in set(stage_resources) | set(upstream):
            if stage not in dirty and any(parent in dirty for parent in upstream.get(stage, ())):
                dirty.add(stage)
                grew = True
    return sorted(dirty)


def match_watch(watch: Mapping[str, Sequence[str]], feed: Mapping[str, Sequence[Any]]) -> Dict[str, List[Any]]:
    """Match a case's own watch list (genes, variants, HPO terms) against a public delta feed, on the user's side (S08 section 4.3, local mode).

    The feed lists changed `genes`, `variants`, `hpo_terms` and `gene_disease_pairs` (gene, disease). Only entries that the watch list names are
    returned, so the platform never needs the case. Empty lists everywhere mean the case is not dirty.
    """
    genes = set(watch.get("genes", ()))
    variants = set(watch.get("variants", ()))
    terms = set(watch.get("hpo_terms", ()))
    return {
        "genes": sorted(g for g in feed.get("genes", ()) if g in genes),
        "variants": sorted(v for v in feed.get("variants", ()) if v in variants),
        "hpo_terms": sorted(t for t in feed.get("hpo_terms", ()) if t in terms),
        "gene_disease_pairs": sorted([g, d] for g, d in feed.get("gene_disease_pairs", ()) if g in genes),
    }


def is_dirty(matches: Mapping[str, Sequence[Any]]) -> bool:
    return any(len(v) for v in matches.values())


def per_look_alpha(alpha_case: float, horizon_looks: int) -> float:
    """The per-look level `alpha_case / horizon_looks`: the Bonferroni split of the cumulative false-alert budget (S08 sections 4.6 and 5, "my pick")."""
    if not (0 < alpha_case < 1) or horizon_looks < 1:
        raise RoutingError("alpha_case must lie between 0 and 1 and horizon_looks must be at least 1")
    return alpha_case / horizon_looks


def independent_looks_false_alert(alpha_per_look: float, looks: int) -> float:
    """P(at least one false alert in `looks` independent looks) = 1 - (1 - alpha)^looks. The upper reference of S08 section 5 (0.517 for 0.02 and 36)."""
    return 1.0 - (1.0 - alpha_per_look) ** looks


@dataclass(frozen=True)
class LookBudget:
    """The look budget of one watch: `used` looks of `horizon_looks` are gone. Immutable: `spend` returns a new budget."""

    alpha_case: float
    horizon_looks: int
    used: int = 0

    @property
    def remaining(self) -> int:
        return max(0, self.horizon_looks - self.used)

    @property
    def level(self) -> float:
        return per_look_alpha(self.alpha_case, self.horizon_looks)

    def spend(self) -> "LookBudget":
        if self.remaining == 0:
            raise RoutingError("the look budget is spent")
        return LookBudget(self.alpha_case, self.horizon_looks, self.used + 1)


def transition_of(prev_status: str, prev_answer: Optional[str], new_status: str, new_answer: Optional[str], *, refuted: bool = False) -> Optional[str]:
    """The alert event of S08 section 4.6: abstain to answer, answer changed, downgrade (an answer withdrawn) or refuted. None when nothing changed."""
    if refuted:
        return "refuted"
    if prev_status == "ABSTAINED" and new_status == "ANSWERED":
        return "abstain_to_answer"
    if prev_status == "ANSWERED" and new_status == "ABSTAINED":
        return "downgrade"
    if prev_status == "ANSWERED" and new_status == "ANSWERED" and prev_answer != new_answer:
        return "answer_changed"
    return None


def alert_decision(transition: Optional[str], *, rule_passed: bool, integrity: str, budget: LookBudget, undatable: Sequence[str] = ()) -> Dict[str, Any]:
    """Raise or withhold one alert (S08 sections 4.6 and 5 (iii)). A withheld alert is logged and the user sees "watch paused", never silence.

    Withheld when the integrity replay mismatched, a needed resource cannot be dated, or the look budget is spent. Otherwise an alert fires only
    when there is a transition and S05's rule passed at the per-look level. Downgrades and refutations fire with the same weight as answers.
    """
    if integrity == "mismatch":
        reason = "integrity_mismatch"
    elif undatable:
        reason = "undatable_resource"
    elif budget.remaining == 0:
        reason = "look_budget_spent"
    else:
        reason = None
    if reason is not None:
        return {"fire": False, "event": transition, "withheld_reason": reason, "banner": "watch paused", "per_look_alpha": budget.level}
    fire = transition is not None and bool(rule_passed)
    return {"fire": fire, "event": transition if fire else None, "withheld_reason": None, "banner": None, "per_look_alpha": budget.level}


def pin_record(pin: Mapping[str, Any]) -> PinRecord:
    """Validate a pin dict against the S08 `PinRef` shape (date quality `release` or `observed`, an ISO release date)."""
    return PinRecord.model_validate(dict(pin))
