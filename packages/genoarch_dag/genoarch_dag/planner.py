"""Planner: dependency closure, topological order, cycle detection and partial plans.

Edges run from the stage that produces an artifact to the stage that requires it. The plan covers the requested stages and everything they
need. Order is deterministic: Kahn's algorithm, ties broken alphabetically. A stage whose required artifact is neither supplied by the
case nor produced by any registered stage cannot run; with ``allow_partial`` it is listed in ``skipped`` with the reason (and so is
everything downstream of it), otherwise planning fails. Cycles are reported by name, for example ``a -> b -> a``, where an arrow reads
"requires something produced by".
"""
from __future__ import annotations

import heapq
from dataclasses import dataclass
from typing import Any, Iterable, Mapping

from .enums import SkipCode
from .errors import ArtifactConflictError, CycleError, PlanError, UnavailableInputsError, UnknownStageError
from .registry import NAME, StageRegistry


@dataclass(frozen=True)
class Edge:
    """An input of a stage: ``producer`` is the producing stage, or None when the case supplies the artifact."""

    artifact: str
    producer: str | None

    def to_dict(self) -> dict[str, Any]:
        return {"artifact": self.artifact, "producer": self.producer}


@dataclass(frozen=True)
class PlanSkip:
    """A stage that cannot run, and why."""

    stage: str
    code: SkipCode
    reason: str
    missing: tuple[str, ...] = ()
    origin_stage: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {"stage": self.stage, "code": self.code.value, "reason": self.reason, "missing": list(self.missing), "origin_stage": self.origin_stage}


@dataclass(frozen=True)
class Plan:
    """Runnable stages in order, skipped stages with reasons, and the input edges of each runnable stage."""

    targets: tuple[str, ...]
    available: tuple[str, ...]
    order: tuple[str, ...]
    skipped: tuple[PlanSkip, ...]
    edges: Mapping[str, tuple[Edge, ...]]
    estimated_credits: int

    def producers_of(self, stage: str) -> tuple[str, ...]:
        """Distinct producing stages that ``stage`` depends on, sorted."""
        return tuple(sorted({e.producer for e in self.edges.get(stage, ()) if e.producer is not None}))

    def skip_for(self, stage: str) -> PlanSkip | None:
        """The skip entry for ``stage``, or None when it is runnable."""
        for item in self.skipped:
            if item.stage == stage:
                return item
        return None

    def to_dict(self) -> dict[str, Any]:
        return {
            "targets": list(self.targets), "available": list(self.available), "order": list(self.order),
            "skipped": [s.to_dict() for s in self.skipped], "estimated_credits": self.estimated_credits,
            "edges": {k: [e.to_dict() for e in v] for k, v in sorted(self.edges.items())},
        }


def _closure(registry: StageRegistry, targets: list[str], avail: frozenset[str]) -> tuple[dict[str, list[Edge]], dict[str, list[str]]]:
    """Walk requirements from the targets; return the edges of every reached stage and its unresolvable artifacts."""
    edges: dict[str, list[Edge]] = {}
    missing: dict[str, list[str]] = {}
    stack = list(reversed(targets))
    while stack:
        name = stack.pop()
        if name in edges:
            continue
        spec = registry.get(name)
        edges[name], missing[name] = [], []
        for artifact in spec.requires:
            if artifact in avail:
                edges[name].append(Edge(artifact, None))
                continue
            producer = registry.producer_of(artifact)
            if producer is None:
                missing[name].append(artifact)
            else:
                edges[name].append(Edge(artifact, producer))
                stack.append(producer)
    return edges, missing


def _find_cycle(preds: Mapping[str, set[str]], remaining: set[str]) -> list[str]:
    """A cycle among stages that Kahn's algorithm could not release, rotated to start at its smallest name."""
    seen: dict[str, int] = {}
    path: list[str] = []
    current = min(remaining)
    while current not in seen:
        seen[current] = len(path)
        path.append(current)
        current = min(p for p in preds[current] if p in remaining)
    ring = path[seen[current]:]
    start = ring.index(min(ring))
    ring = ring[start:] + ring[:start]
    return ring + [ring[0]]


def _topological(names: Iterable[str], preds: Mapping[str, set[str]]) -> list[str]:
    """Kahn's algorithm with alphabetical tie-breaking; raise CycleError when some stages are never released."""
    names = list(names)
    waiting = {n: set(preds[n]) for n in names}
    consumers: dict[str, list[str]] = {n: [] for n in names}
    for n in names:
        for p in preds[n]:
            consumers[p].append(n)
    heap = [n for n in names if not waiting[n]]
    heapq.heapify(heap)
    order: list[str] = []
    while heap:
        n = heapq.heappop(heap)
        order.append(n)
        for c in consumers[n]:
            waiting[c].discard(n)
            if not waiting[c]:
                heapq.heappush(heap, c)
    if len(order) < len(names):
        raise CycleError(_find_cycle(preds, set(names) - set(order)))
    return order


def plan(registry: StageRegistry, targets: Iterable[str], available: Iterable[str] = (), *, allow_partial: bool = True) -> Plan:
    """Plan the requested stages against the artifacts the case supplies.

    Raises UnknownStageError, CycleError, ArtifactConflictError (an artifact both supplied and produced inside the plan) and, when
    ``allow_partial`` is false, UnavailableInputsError.
    """
    target_names = sorted(set(targets))
    if not target_names:
        raise PlanError("no stages were requested")
    for name in target_names:
        if name not in registry:
            raise UnknownStageError(f"no stage named {name!r}")
    avail = frozenset(available)
    for artifact in avail:
        if not isinstance(artifact, str) or not NAME.fullmatch(artifact):
            raise PlanError(f"available artifact {artifact!r} does not match {NAME.pattern}")

    edges, missing = _closure(registry, target_names, avail)
    for name in sorted(edges):
        for artifact in registry.get(name).produces:
            if artifact in avail:
                raise ArtifactConflictError(f"artifact {artifact!r} is supplied by the case and also produced by stage {name!r}")
    preds = {n: {e.producer for e in edges[n] if e.producer is not None} for n in edges}
    topo = _topological(edges, preds)

    skipped: list[PlanSkip] = []
    skip_by_stage: dict[str, PlanSkip] = {}
    order: list[str] = []
    for name in topo:
        if missing[name]:
            quoted = ", ".join(repr(a) for a in missing[name])
            item = PlanSkip(name, SkipCode.INPUT_UNAVAILABLE, f"required artifact {quoted} is not supplied by the case and no registered stage produces it",
                            tuple(missing[name]), name)
        else:
            bad = sorted(p for p in preds[name] if p in skip_by_stage)
            if not bad:
                order.append(name)
                continue
            origin = skip_by_stage[bad[0]].origin_stage or bad[0]
            item = PlanSkip(name, SkipCode.UPSTREAM_SKIPPED, f"upstream stage {bad[0]!r} is skipped", (), origin)
        skipped.append(item)
        skip_by_stage[name] = item
    if skipped and not allow_partial:
        raise UnavailableInputsError([s.stage for s in skipped])
    return Plan(
        targets=tuple(target_names), available=tuple(sorted(avail)), order=tuple(order), skipped=tuple(skipped),
        edges={n: tuple(sorted(edges[n], key=lambda e: e.artifact)) for n in order},
        estimated_credits=sum(registry.get(n).estimated_credits for n in order),
    )
