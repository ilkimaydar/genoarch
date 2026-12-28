"""Release-delta attribution (S08 section 4.4, backlog task 9): which changed releases explain a flipped verdict.

For two runs with different verdicts, the changed pins are the set to explain. `replay(applied)` is supplied by the caller: it returns the verdict of the
old run with exactly the pins in `applied` (identified by their new pin ids) swapped to their new releases. In the platform it re-runs the
deterministic stages from cached responses and makes no external call; here it is any pure function, so the engine is tested on AND/OR toys with exact
analytic answers (S08 section 8 (b)). The engine itself reads no clock, no file and no network.

What the report holds: the changed pins in release order; every minimal sufficient set (exhaustive when at most 8 pins changed, which is at most 255
replays; otherwise ONE minimal set by greedy reduction in the style of delta debugging [ZH02], which is not claimed to be all of them); the necessary
pins; the chronological first flip (a display aid, order-dependent); the code-only replay (old pins, new code); the integrity check (R0's spec replayed
as of its date reproduces R0's hash); and the resources that cannot be replayed (`unattributable`). Attribution describes the platform's deterministic
function, not biology (S08 section 4.4).
"""

from __future__ import annotations

from itertools import combinations
from typing import Any, Callable, Dict, FrozenSet, Hashable, List, Mapping, Optional, Sequence

from .common import RoutingError

EXHAUSTIVE_LIMIT = 8  # S08 section 4.4 (c): every non-empty subset is replayed when |delta| <= 8 (255 replays)
TRANSITIONS = ("abstain_to_answer", "answer_changed", "downgrade", "refuted")

Replay = Callable[[FrozenSet[int]], Hashable]


def _order(changed: Sequence[Mapping[str, Any]]) -> List[Mapping[str, Any]]:
    return sorted(changed, key=lambda c: (str(c["published_at"]), c["to_pin"]))


def minimal_sufficient_sets(pin_ids: Sequence[int], replay: Replay, target: Hashable) -> List[List[int]]:
    """All minimal subsets of `pin_ids` whose replay gives `target`, by exhaustive search in order of size (subsets of a found set are skipped).

    A set is sufficient when `replay(set) == target`; it is minimal when no proper subset is sufficient. The empty set is never reported (it is the old run).
    """
    found: List[FrozenSet[int]] = []
    ids = sorted(pin_ids)
    for size in range(1, len(ids) + 1):
        for subset in combinations(ids, size):
            candidate = frozenset(subset)
            if any(known <= candidate for known in found):
                continue
            if replay(candidate) == target:
                found.append(candidate)
    return sorted((sorted(s) for s in found), key=lambda s: (len(s), s))


def greedy_minimal_set(ordered_ids: Sequence[int], replay: Replay, target: Hashable) -> List[int]:
    """One 1-minimal sufficient set: start from all pins and drop each in release order when the replay still gives `target`. Not all minimal sets."""
    keep = list(ordered_ids)
    for pin in list(ordered_ids):
        trial = [p for p in keep if p != pin]
        if trial and replay(frozenset(trial)) == target:
            keep = trial
    return sorted(keep)


def attribute_release_delta(
    changed: Sequence[Mapping[str, Any]],
    replay: Replay,
    *,
    old_verdict: Hashable,
    new_verdict: Hashable,
    run_from: str,
    run_to: str,
    transition: str,
    code_replay: Callable[[], Hashable],
    replayed_hash: Optional[str] = None,
    stored_hash: Optional[str] = None,
    unattributable: Sequence[str] = (),
    input_changes: Sequence[str] = (),
) -> Dict[str, Any]:
    """Build the `ReleaseDeltaReport` of S08 section 2 (plus SB7's `input_changes`) for one verdict flip.

    `changed` rows hold `resource`, `from_pin`, `to_pin` and `published_at`. Pins of resources named in `unattributable` (session-only or class D) are
    never replayed; if the attributable pins alone cannot reproduce `new_verdict`, `minimal_sets` is empty and the report says so by that emptiness.
    `code_replay()` returns the verdict of the old pins under the new code: `same` when it equals `old_verdict`, else `flipped`.
    Integrity is `reproduced` when `replayed_hash == stored_hash`, `mismatch` when both are given and differ, `not_run` otherwise.
    """
    if transition not in TRANSITIONS:
        raise RoutingError("transition is not one of the four transitions")
    if old_verdict == new_verdict:
        raise RoutingError("the two runs have the same verdict, so there is nothing to attribute")
    if not changed:
        raise RoutingError("no pin changed, so there is nothing to attribute")
    cache: Dict[FrozenSet[int], Hashable] = {}

    def cached(applied: FrozenSet[int]) -> Hashable:
        if applied not in cache:
            cache[applied] = replay(applied)
        return cache[applied]

    skip = set(unattributable)
    ordered = _order(changed)
    attributable = [c for c in ordered if c["resource"] not in skip]
    ids = [c["to_pin"] for c in attributable]
    method = "exhaustive" if len(ids) <= EXHAUSTIVE_LIMIT else "greedy"
    if ids and cached(frozenset(ids)) == new_verdict:
        minimal = minimal_sufficient_sets(ids, cached, new_verdict) if method == "exhaustive" else [greedy_minimal_set(ids, cached, new_verdict)]
        necessary = sorted(p for p in ids if cached(frozenset(ids) - {p}) != new_verdict) if len(ids) > 1 else sorted(ids)
    else:
        minimal, necessary = [], []
    flip: Optional[int] = None
    applied: List[int] = []
    for pin in ids:
        applied.append(pin)
        if cached(frozenset(applied)) != old_verdict:
            flip = pin
            break
    if replayed_hash is None or stored_hash is None:
        integrity = "not_run"
    else:
        integrity = "reproduced" if replayed_hash == stored_hash else "mismatch"
    return {
        "run_from": run_from,
        "run_to": run_to,
        "transition": transition,
        "changed": [{"resource": c["resource"], "from_pin": c["from_pin"], "to_pin": c["to_pin"], "published_at": str(c["published_at"])} for c in ordered],
        "minimal_sets": minimal,
        "necessary_pins": necessary,
        "chronological_flip_pin": flip,
        "method": method,
        "code_only_replay": "same" if code_replay() == old_verdict else "flipped",
        "unattributable": sorted(skip & {c["resource"] for c in changed}),
        "integrity": integrity,
        "input_changes": sorted(set(input_changes)),
        "replays_run": len(cache),
    }
