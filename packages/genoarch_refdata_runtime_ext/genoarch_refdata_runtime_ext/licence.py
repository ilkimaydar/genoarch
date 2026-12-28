"""SF5 4.2 licence rule and the fail-closed gate (task T-03; OWNER D-SF5-2 under its default, label DEFAULT_ASSUMED).

The class is derived from the per-source readings, never typed: if every reading is A or B the stricter wins; any other disagreement, or unread terms
(unless only D readings stand beside them), gives U (unresolved, needs a person). U fails closed: hash-only pin, no mirror, no export of content,
run taint C, routes closed. A person leaves U by recording class, date and evidence (`record_decision`); this module never records one by itself.

`licence_gated` is the gate in `@resource` form: it composes `genoarch_resources.resource` (declaration) and refuses at call time. Class-letter
vocabulary follows IFC04 TH08 (the shipped A to D plus U); where the register's single-row class differs from the reconciled class, the stricter reading is
used here (SF5 4.2) and the register class stays the register's (IFC04 TH09).
"""

from __future__ import annotations

import functools
from dataclasses import dataclass
from typing import Any, Callable, Iterable, Mapping, Optional

from genoarch_resources import resource as declare_resource

from ._common import DEFAULT_ASSUMED, is_iso_date
from .decisions import Settings
from .models import Registry, Release, Resource

_CLASSES = ("A", "B", "C", "D")  # the classes a person can record; anything else is U, so the gate fails closed (VER20-08)


@dataclass(frozen=True)
class Reading:
    """One source's reading of a resource's terms: the source, a class (A, B, C, D, or ? when the terms were not read) and the reading in words."""

    source: str
    cls: str
    reading: str

    def to_dict(self) -> dict[str, str]:
        return {"source": self.source, "class": self.cls, "reading": self.reading}


def _cls(item: Any) -> str:
    if isinstance(item, Reading):
        return item.cls
    return str(item["class"])


def reconcile(reported: Iterable[Any]) -> str:
    """Derive the platform class from the readings (SF5 4.2). Accepts `Reading` objects or dictionaries with a `class` key."""
    classes = {_cls(r) for r in reported}
    unread = "?" in classes
    classes.discard("?")
    if not classes <= set(_CLASSES):  # a letter outside A to D is never a class (VER20-08)
        return "U"
    if unread:
        return "D" if classes == {"D"} else "U"
    if not classes:
        return "U"
    if classes <= {"A", "B"}:
        return "B" if "B" in classes else "A"
    return next(iter(classes)) if len(classes) == 1 else "U"


class DecisionIncomplete(ValueError):
    """A recorded decision needs a class, a date and evidence (SF5 4.2)."""


def record_decision(registry: Registry, resource_id: str, cls: str, decision_id: str, choice: str, *, recorded_by: str, on: str, evidence: str) -> Registry:
    """Return a new registry in which a person has recorded the class of one resource. Refuses an incomplete record; never called by the library itself."""
    if cls not in ("A", "B", "C", "D"):
        raise DecisionIncomplete("a recorded class is A, B, C or D")
    if not (recorded_by and evidence and is_iso_date(on)):
        raise DecisionIncomplete("a decision records who, the date (YYYY-MM-DD) and the evidence")
    entry = registry.get(resource_id)
    if entry is None:
        raise KeyError(resource_id)
    licence = dict(entry.licence)
    licence["class"] = cls
    licence["decision"] = {"id": decision_id, "choice": choice, "recorded_by": recorded_by, "on": on, "evidence": evidence}
    return registry.with_resource(Resource(**{**entry.__dict__, "licence": licence}))


def effective_class(resource: Resource, release: Optional[Release] = None) -> str:
    """A release's own class when it has one (AlphaMissense), else the resource class. A `per_release` resource with no class on the release, and any
    letter outside A to D, is U (VER20-08: registry validation refuses such a letter, this is the second line)."""
    cls = release.licence_class if release is not None and release.licence_class else resource.licence_class
    return cls if cls in _CLASSES else "U"


def mirror_ok(resource: Resource, release: Optional[Release], settings: Settings = Settings()) -> bool:
    """Mirrors hold only the classes in `settings.mirror_classes` (D-SF5-3 default A and B) and never a resource on archive hold (G03-022)."""
    return effective_class(resource, release) in settings.mirror_classes and not bool(resource.archive_hold)


@dataclass(frozen=True)
class GateResult:
    """What the licence gate says about one resource (and release)."""

    resource_id: str
    licence_class: str
    route_open: bool
    persist: bool
    hash_only: bool
    mirror: bool
    export: str
    taint: Optional[str]
    code: Optional[str]
    reason: Optional[str]
    label: str = DEFAULT_ASSUMED

    def to_dict(self) -> dict[str, Any]:
        return {
            "resource_id": self.resource_id,
            "licence_class": self.licence_class,
            "route_open": self.route_open,
            "persist": self.persist,
            "hash_only": self.hash_only,
            "mirror": self.mirror,
            "export": self.export,
            "taint": self.taint,
            "code": self.code,
            "reason": self.reason,
            "label": self.label,
        }


def evaluate(resource: Resource, release: Optional[Release] = None, settings: Settings = Settings()) -> GateResult:
    """Fail-closed gate for one resource. U: hash-only, no mirror, no content export, taint C, route closed. A gated resource routes only under the profile
    its gate names."""
    cls = effective_class(resource, release)
    gate = resource.operator_gate
    gate_ok = not gate or gate.get("requires") == settings.operator_profile
    route_open = cls in _CLASSES and gate_ok
    code = reason = None
    if not route_open:
        code, reason = "LICENCE_ROUTE_CLOSED", ("class_unresolved" if cls == "U" else "operator_profile_not_declared")
    return GateResult(
        resource_id=resource.resource_id,
        licence_class=cls,
        route_open=route_open,
        persist=cls in ("A", "B", "C"),
        hash_only=cls == "U",
        mirror=mirror_ok(resource, release, settings),
        export="full" if cls in ("A", "B") else "id_hash_url",
        taint="C" if cls in ("C", "U") else None,
        code=code,
        reason=reason,
    )


def run_taint(results: Iterable[GateResult]) -> str:
    """The run's licence taint: C when any used resource is class C or U, else none (the SF5 reference output's rule)."""
    return "C" if any(r.taint == "C" for r in results) else "none"


class LicenceRefused(RuntimeError):
    """A gated call was refused: a route is closed or an id has no registry row (fail closed)."""

    def __init__(self, code: str, resource_ids: Iterable[str], detail: str) -> None:
        self.code = code
        self.resource_ids = tuple(resource_ids)
        super().__init__(f"{code}: {detail}")


def check_resources(registry: Registry, resource_ids: Iterable[str], settings: Settings = Settings()) -> list[GateResult]:
    """Gate results for each id; an id with no registry row is closed with reason `unregistered_resource`."""
    out: list[GateResult] = []
    for rid in resource_ids:
        entry = registry.get(rid)
        if entry is None:
            out.append(GateResult(rid, "U", False, False, True, False, "id_hash_url", "C", "LICENCE_ROUTE_CLOSED", "unregistered_resource"))
        else:
            out.append(evaluate(entry, None, settings))
    return out


def licence_gated(
    registry: Registry, *resource_ids: str, settings: Settings = Settings(), taint_sink: Optional[Callable[[Mapping[str, Any]], None]] = None
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """`@resource` with teeth: declares the ids with `genoarch_resources.resource` and, when the function is called, refuses unless every route is open.

    A taint record (the gate results and the run taint) goes to `taint_sink` before the call when one is given. The function's own arguments pass through.
    """

    def decorate(func: Callable[..., Any]) -> Callable[..., Any]:
        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            results = check_resources(registry, resource_ids, settings)
            closed = [r for r in results if not r.route_open]
            if closed:
                raise LicenceRefused(
                    closed[0].code or "LICENCE_ROUTE_CLOSED", [r.resource_id for r in closed], ", ".join(f"{r.resource_id} ({r.reason})" for r in closed)
                )
            if taint_sink is not None:
                taint_sink({"resources": [r.to_dict() for r in results], "run_taint": run_taint(results)})
            return func(*args, **kwargs)

        declare_resource(*resource_ids)(wrapper)
        return wrapper

    return decorate
