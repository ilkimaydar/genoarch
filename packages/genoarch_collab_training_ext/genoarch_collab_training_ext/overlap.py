"""Overlap check against a pinned store, with ancestor closure and a threshold study (SL11 backlog task B4; owner decision D-SL11-7).

`genoarch_training.check_overlap` compares the present-term sets as they are (the prototype metric). SL11 4.1 says production adds ancestor closure: a case that
lists a parent term where a stored case lists its child is a near copy that the plain metric misses. This module closes every set under a parent map before it
takes the Jaccard value, and runs a small study of how many candidate cases each threshold would reject.

No store is held here. The caller passes a `StoreFixture`: a pin tag, the cases (id to term ids), and a parent map. The only fixture in the tests is SYNTHETIC
with an
invented term range. The real store (BSD-3-Clause code licence per SL11 section 3; the data licence and the Zenodo record are UNVERIFIED) and the real ontology
file (LICENCE: HPO) are not read and not downloaded. The threshold 0.8 is the spec's own pick and untuned; the study is exploratory and never a claim.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Optional

from genoarch_training import jaccard

from .settings import DefaultLabel, ExtSettings

__all__ = ["StoreFixture", "ancestor_closure", "closure_overlap", "load_store_fixture", "pin_label", "pin_problems", "threshold_study"]


@dataclass(frozen=True)
class StoreFixture:
    """A pinned store as the caller supplies it: the release tag, the licence status as read (UNVERIFIED unless a person recorded more), the cases and the
    parent map."""

    pin_tag: str
    licence_status: str
    cases: Mapping[str, tuple[str, ...]]
    parents: Mapping[str, tuple[str, ...]]


def load_store_fixture(doc: Mapping[str, Any]) -> StoreFixture:
    """Read a store fixture from a decoded JSON document. It must carry `synthetic_notice`, a tag, a licence status, cases and a parent map."""
    from ._base import EXAMPLE_HEADER

    if doc.get("synthetic_notice") != EXAMPLE_HEADER:
        raise ValueError("a store fixture carries the synthetic notice")
    cases = {str(k): tuple(sorted(set(v))) for k, v in dict(doc["cases"]).items()}
    parents = {str(k): tuple(v) for k, v in dict(doc["parents"]).items()}
    return StoreFixture(str(doc["store_tag"]), str(doc["licence_status"]), cases, parents)


def ancestor_closure(term_ids: Iterable[str], parents: Mapping[str, Sequence[str]]) -> frozenset[str]:
    """The terms and every ancestor reachable through the parent map. A cycle in the map ends the walk (each term is visited once)."""
    seen: set[str] = set()
    stack = list(term_ids)
    while stack:
        term = stack.pop()
        if term in seen:
            continue
        seen.add(term)
        stack.extend(parents.get(term, ()))
    return frozenset(seen)


def closure_overlap(present_ids: Iterable[str], store: StoreFixture, threshold: float, own_id: Optional[str] = None) -> dict[str, Any]:
    """Largest Jaccard value between the closed term set of a candidate and the closed set of any stored case: `{max_jaccard, nearest, passed, metric}`."""
    mine = ancestor_closure(present_ids, store.parents)
    best, nearest = 0.0, None
    for cid in sorted(store.cases):
        if cid == own_id:
            continue
        score = jaccard(mine, ancestor_closure(store.cases[cid], store.parents))
        if score > best:
            best, nearest = score, cid
    return {"max_jaccard": round(best, 3), "nearest": nearest, "passed": best < threshold, "metric": "jaccard_on_ancestor_closure"}


def threshold_study(candidates: Mapping[str, Iterable[str]], store: StoreFixture, thresholds: Sequence[float]) -> list[dict[str, Any]]:
    """For each threshold, how many candidates the closed metric would reject and how many the plain metric would reject. Exploratory: no claim follows from
    it."""
    rows = []
    plain = {cid: max((jaccard(ids, v) for v in store.cases.values()), default=0.0) for cid, ids in candidates.items()}
    closed = {cid: closure_overlap(ids, store, 1.01)["max_jaccard"] for cid, ids in candidates.items()}
    for t in sorted(thresholds):
        rows.append(
            {
                "threshold": t,
                "candidates": len(candidates),
                "rejected_plain": sum(1 for v in plain.values() if v >= t),
                "rejected_closed": sum(1 for v in closed.values() if v >= t),
                "label": "exploratory",
            }
        )
    return rows


def pin_problems(store: StoreFixture, settings: ExtSettings = ExtSettings()) -> list[str]:
    """Problems with the pin: the fixture's tag must equal the store pin of D-SL11-7 held in the settings (default 0.1.27, `DEFAULT_ASSUMED`)."""
    problems = []
    if store.pin_tag != settings.store_pin:
        problems.append(f"the store tag {store.pin_tag} is not the pinned tag {settings.store_pin}")
    return problems


def pin_label(settings: ExtSettings = ExtSettings()) -> tuple[DefaultLabel, ...]:
    """The `DEFAULT_ASSUMED` label of the store pin."""
    return settings.labels("D-SL11-7")
