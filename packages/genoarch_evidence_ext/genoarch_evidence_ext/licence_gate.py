"""Backlog S4-04: the `@resource` wiring of the S04 licence gate (classes, run modes, DENIED), built under decision S04:O1 (DEFAULT_ASSUMED).

The sibling package `genoarch_evidence` already holds the predictor table and the run-mode gate (`licences.gate`). What it lacks is the link to the resource
register: this module declares, with the `@resource` decorator of `genoarch_resources`, which register rows each predictor use stands on, asks the register for
their licence classes, and lets a use through only when BOTH gates agree. The register is the project's reading of each licence (rows L02A and L02B, read on
2026-12-23 by the licence agents); this module reads it and decides nothing about the terms themselves. Accepting a licence is a person's act and nothing here
does it.

Rules, in order, for one predictor use:

1. The S04 table gate (`genoarch_evidence.licences.gate`) must allow it: known predictor, known mode, a version that can be dated in a dated run.
2. Every register row the use declares must exist (an id with no row is refused: the terms are unknown) and its platform class must fit the mode:
   `open_only` takes classes A and B; `academic_nc` takes A to D but never U (unresolved); `byo` takes any class and notes that the person's own licence
   applies.
3. Decision S04:O1. Default `no_credits_on_academic_nc`: a run that charges credits is refused a predictor of class D in `academic_nc` mode. The other value,
   `no_persisted_class_d_points`, refuses a class D predictor when the run stores derived points and does not look at credits.
4. A difference between the class of the table and the class of the register is listed as a note and the stricter class is applied; it is never resolved
   silently.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Mapping, Optional, Sequence, Tuple

import genoarch_resources
from genoarch_evidence import licences as s04_licences
from genoarch_resources import Register, resource, resources_of

from .settings import DEFAULT_SETTINGS, ExtSettings
from .wording import RUO_NOTICE, render

# Rows of the shipped seed registers (L02A data resources, L02B models and services) that describe each predictor of S04 section 3.1. A predictor that is in
# the S04 table but has no row here (BayesDel, MutPred2, VEST4, VARITY_R) is refused with UNREGISTERED_RESOURCE: its terms are unknown.
PREDICTOR_ROWS: Mapping[str, Tuple[str, ...]] = {
    "alphamissense": ("L02B-001",),
    "esm1b": ("L02B-009",),
    "revel": ("L02B-003",),
    "cadd": ("L02B-002",),
    "spliceai": ("L02B-004",),
    "pangolin": ("L02B-006",),
    "alphagenome": ("L02B-007", "L02B-008"),
}
# Data resources that S04 context reads (S04 section 3.2): used by `context` and the notes of the README.
DATA_ROWS: Mapping[str, Tuple[str, ...]] = {
    "gnomad": ("L02A-01",),
    "clinvar": ("L02A-02",),
    "clingen": ("L02A-11",),
    "vep": ("L02A-54",),
    "mavedb": ("L02A-60",),
}

_ORDER = {"A": 0, "B": 1, "C": 2, "D": 3, "U": 4}
OPEN_LETTERS = ("A", "B")
RESOLVES = {
    "UNKNOWN_PREDICTOR": ("add_register_row",),
    "UNKNOWN_MODE": ("choose_known_mode",),
    "NOT_DATABLE": ("choose_later_asof",),
    "NO_VERSION_BY_ASOF": ("choose_later_asof",),
    "MODE_FORBIDS": ("choose_academic_nc_run", "supply_own_licence"),
    "CREDITS_ON_NC_RUN": ("run_without_credits", "supply_own_licence"),
    "DERIVED_POINTS_NOT_STORED": ("run_without_storing_points", "supply_own_licence"),
    "UNREGISTERED_RESOURCE": ("add_register_row",),
    "UNRESOLVED_CLASS": ("owner_reads_terms",),
}


@lru_cache(maxsize=1)
def seed_register() -> Register:
    """The register of the two shipped seed files (L02A and L02B), read once per process."""
    seed = Path(genoarch_resources.__file__).resolve().parent.parent / "seed"
    return Register.from_files([seed / "L02A_data_resources.tsv", seed / "L02B_models_services.tsv"])


def declared_use(name: str) -> Callable[[], None]:
    """A function that declares, through `@resource`, the register rows that predictor `name` stands on. The function does nothing when called."""
    rows = PREDICTOR_ROWS.get(name, ())

    @resource(*rows)
    def use() -> None:
        """Declaration only: the rows are read by `gate_use`."""

    use.predictor = name  # type: ignore[attr-defined]
    return use


@dataclass(frozen=True)
class RunContext:
    """What the gate needs to know about a run: its licence mode, whether it charges credits, whether it stores derived points, and its as-of date."""

    mode: str
    charging: bool = False
    persists_derived_points: bool = False
    as_of: Optional[str] = None


@dataclass(frozen=True)
class UseDecision:
    """The verdict on one predictor use. `denied` carries the reason code and the fixed message; `notes` are listed differences, never resolved."""

    predictor: str
    allowed: bool
    reason: str
    licence_class: Optional[str]
    resources: Tuple[str, ...]
    message: Optional[str] = None
    resolves_with: Tuple[str, ...] = ()
    notes: Tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "predictor": self.predictor,
            "allowed": self.allowed,
            "reason": self.reason,
            "licence_class": self.licence_class,
            "resources": list(self.resources),
            "message": self.message,
            "resolves_with": list(self.resolves_with),
            "notes": list(self.notes),
        }


def _strictest(letters: Sequence[str]) -> Optional[str]:
    return max(letters, key=lambda letter: _ORDER[letter]) if letters else None


def _deny(name: str, reason: str, rows: Tuple[str, ...], klass: Optional[str], mode: str, notes: Tuple[str, ...], as_of: Optional[str] = None) -> UseDecision:
    if reason == "CREDITS_ON_NC_RUN":
        message = render("CREDITS_ON_NC_RUN", predictor=name, mode=mode)
    elif reason == "DERIVED_POINTS_NOT_STORED":
        message = render("DERIVED_POINTS_NOT_STORED", predictor=name)
    elif reason in ("UNREGISTERED_RESOURCE", "UNKNOWN_PREDICTOR"):
        message = render("UNREGISTERED_RESOURCE", predictor=name)
    elif reason == "UNKNOWN_MODE":
        message = render("UNKNOWN_MODE", predictor=name)
    elif reason in ("NOT_DATABLE", "NO_VERSION_BY_ASOF"):
        message = render("NO_DATED_VERSION", predictor=name, as_of=as_of or "the as-of date")
    elif reason == "UNRESOLVED_CLASS":
        message = render("UNRESOLVED_CLASS", predictor=name)
    else:
        message = render("LICENCE_DENIED", predictor=name, mode=mode)
    return UseDecision(name, False, reason, klass, rows, message, RESOLVES.get(reason, ("owner_reads_terms",)), notes)


def gate_use(target: Any, ctx: RunContext, *, register: Optional[Register] = None, settings: ExtSettings = DEFAULT_SETTINGS) -> UseDecision:
    """May a predictor use proceed in this run? `target` is a predictor name or a function made by `declared_use` (or any function decorated with `@resource`
    that has a `predictor` attribute). Fails closed: every unknown is a refusal."""
    register = register if register is not None else seed_register()
    if callable(target):
        name = getattr(target, "predictor", "")
        rows = tuple(resources_of(target))
    else:
        name = str(target)
        rows = PREDICTOR_ROWS.get(name, ())
    table = s04_licences.gate(name, ctx.mode, ctx.as_of)
    notes: list[str] = []
    if not table.allowed:
        return _deny(name, table.reason if table.reason != "ok" else "MODE_FORBIDS", rows, table.licence_class, ctx.mode, tuple(notes), ctx.as_of)
    if not rows:
        return _deny(name, "UNREGISTERED_RESOURCE", rows, table.licence_class, ctx.mode, tuple(notes))
    letters: list[str] = []
    for row_id in rows:
        row = register.get(row_id)
        if row is None:
            return _deny(name, "UNREGISTERED_RESOURCE", rows, table.licence_class, ctx.mode, tuple(notes))
        letters.append(row.platform_class)
    register_class = _strictest(letters)
    assert register_class is not None
    table_class = table.licence_class or "U"
    klass = _strictest([register_class, table_class])
    if register_class != table_class:
        notes.append(render("REGISTER_DISAGREES", predictor=name, a=table_class, b=register_class))
    if ctx.mode == "open_only" and klass not in OPEN_LETTERS:
        return _deny(name, "MODE_FORBIDS", rows, klass, ctx.mode, tuple(notes))
    if ctx.mode == "academic_nc" and klass == "U":
        return _deny(name, "UNRESOLVED_CLASS", rows, klass, ctx.mode, tuple(notes))
    if settings.value("S04:O1") == "no_credits_on_academic_nc":
        if ctx.mode == "academic_nc" and ctx.charging and klass == "D":
            return _deny(name, "CREDITS_ON_NC_RUN", rows, klass, ctx.mode, tuple(notes))
    elif ctx.persists_derived_points and klass == "D":
        return _deny(name, "DERIVED_POINTS_NOT_STORED", rows, klass, ctx.mode, tuple(notes))
    return UseDecision(name, True, "ok", klass, rows, None, (), tuple(notes))


def gate_run(names: Sequence[str], ctx: RunContext, *, register: Optional[Register] = None, settings: ExtSettings = DEFAULT_SETTINGS) -> dict[str, Any]:
    """The `licence` block of S04's output (`{mode, used, denied}`) for several predictors, with the decision stamp and the notice."""
    register = register if register is not None else seed_register()
    decisions = [gate_use(n, ctx, register=register, settings=settings) for n in sorted(set(names))]
    return {
        "mode": ctx.mode,
        "used": [d.predictor for d in decisions if d.allowed],
        "denied": [d.to_dict() for d in decisions if not d.allowed],
        "decisions_detail": [d.to_dict() for d in decisions],
        "decisions": settings.stamps("S04:O1"),
        "notice": RUO_NOTICE,
    }
