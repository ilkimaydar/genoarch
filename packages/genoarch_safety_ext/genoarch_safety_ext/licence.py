"""Licence wiring (task B14) under the register-wins default of IFC04 theme TH09, with TH08 for class U and decision D1 for class C.

`genoarch_safety` tags every source with the class that S14 3 gives it and reports, through `licence_crosscheck`, where the licence register says
otherwise; the class of S14 3 stays in force there. This module wires the register in. For every source it resolves an effective class, then:

* `read`: the effective class equals S14's, so the source is read as before;
* `read_relabel`: the classes differ and the effective one is A, B or D, so the source is read and its flags and resource rows are relabelled
  (class D means request-scoped: `persist` is false);
* `gate`: the effective class is U (unresolved, or no register row) or a share-alike class that has no panel here, so the source is not read and its
  coverage row is `NOT_ASSESSED_LICENCE` with a reason. A gap is never a finding of absence.

Every row says which side won and whether the result is stricter or looser than S14's class, and carries the verification word UNVERIFIED while a
terms reading is open. Nothing here accepts terms, reads a terms page or decides for the owner: the register is read, never changed.
Decisions: IFC04:TH09 (register wins), IFC04:TH08 (U fails closed), S14:D1 (share-alike panel).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Optional

from genoarch_safety import S14Output, SourceOutcome, SourceReader, SourceSpec, Subject
from genoarch_safety.models import Resource
from genoarch_safety.sources import SOURCES

from .defaults import Settings
from .rebuild import flag_with, rebuild_output
from .sources_ext import EXT_SOURCES

CLASS_RANK = {"A": 0, "B": 1, "C": 2, "D": 3, "U": 4}
NEXT_STEP_LICENCE = (
    "Next step: a person reads the terms of this source and records its class in the register (decision IFC04:TH09), or chooses another value in the settings."
)
REASON_UNRESOLVED = "The register holds no resolved licence class for this source, so it was not read (assumed default IFC04:TH09)"
REASON_SHARE_ALIKE = "The licence class of this source is share-alike and no panel exists for it here, so it was not read (assumed default S14:D1)"

# The `source.name` that each module of genoarch_safety writes on its flags, mapped to the source key (read from modules.py of that package; a
# test compares this map with the names found there, so a renamed source cannot pass unnoticed). Open Targets rows carry their own per-datasource class.
FLAG_SOURCE_KEYS: dict[str, str] = {
    "ClinGen dosage sensitivity": "clingen",
    "GWAS Catalog": "gwas",
    "FinnGen R12": "finngen",
    "openFDA drug label": "fda_label",
    "Drugs@FDA": "drugsfda",
    "openFDA drug event": "faers",
    "ClinicalTrials.gov": "ctgov",
    "DailyMed label history": "dailymed",
}


@dataclass(frozen=True)
class WiringRow:
    """The licence decision for one source: both classes, the effective one, what is done, and why."""

    key: str
    source: str
    s14_class: str
    register_id: Optional[str]
    register_class: str  # A to D, U, or "missing" when no register row exists
    effective_class: str
    action: str  # read, read_relabel or gate
    reason: str  # the coverage reason for a gate, else ""
    direction: str  # same, stricter, looser or unresolved (compared with the class of S14 3)
    basis: str
    verification: str = "UNVERIFIED"

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "s14_class": self.s14_class,
            "register_id": self.register_id,
            "register_class": self.register_class,
            "effective_class": self.effective_class,
            "action": self.action,
            "direction": self.direction,
            "basis": self.basis,
            "verification": self.verification,
            **({"reason": self.reason} if self.reason else {}),
        }


def register_class(register: Any, register_id: Optional[str]) -> str:
    """The platform class letter of a register row, or `missing`. The register is any object with `get(id)`, as in `licence_crosscheck`."""
    if register is None or register_id is None:
        return "missing"
    row = register.get(register_id)
    return "missing" if row is None else str(row.licence_class.platform_class)


def decide(spec: SourceSpec, register: Any, settings: Settings) -> WiringRow:
    """Resolve the effective class of one source under the settings, then the action."""
    s14, reg = spec.licence_class, register_class(register, spec.register_id)
    if settings.licence_authority == "spec":
        effective, basis = s14, "the class of S14 3 (the caller's choice)"
    elif settings.licence_authority == "fail_closed":
        effective, basis = (s14 if reg == s14 else "U"), "a disputed or missing register row is unresolved (alternative to TH09 default)"
    else:
        effective, basis = (reg if reg != "missing" else "U"), "the register wins (IFC04 TH09)"
    if effective == "U" and settings.unresolved_class == "as_class_d":
        effective, basis = "D", basis + "; class U is read as class D (alternative to TH08 default)"
    reason, action = "", "read"
    if effective == "U":
        action, reason = "gate", REASON_UNRESOLVED
    elif effective == "C" and spec.key != "chembl":
        action, reason = "gate", REASON_SHARE_ALIKE
    elif effective != s14:
        action = "read_relabel"
    if reg == "missing" and settings.licence_authority != "spec":
        direction = "unresolved"
    elif CLASS_RANK[effective] == CLASS_RANK[s14]:
        direction = "same"
    else:
        direction = "stricter" if CLASS_RANK[effective] > CLASS_RANK[s14] else "looser"
    return WiringRow(spec.key, spec.coverage_name, s14, spec.register_id, reg, effective, action, reason, direction, basis)


def build_wiring(register: Any, settings: Settings) -> dict[str, WiringRow]:
    """One row per source of `genoarch_safety` and of this package, in key order."""
    specs = {**SOURCES, **EXT_SOURCES}
    return {key: decide(specs[key], register, settings) for key in sorted(specs)}


def disagreements(wiring: Mapping[str, WiringRow]) -> list[dict[str, Any]]:
    """The rows where the register class differs from S14's: what `licence_crosscheck` reports, with the effective class and direction added."""
    return [row.to_dict() for row in wiring.values() if row.register_class != row.s14_class]


class LicenceWiredReader:
    """A `SourceReader` that applies the wiring first: a gated source is never read, and its outcome is a typed licence gap."""

    def __init__(self, inner: SourceReader, wiring: Mapping[str, WiringRow]) -> None:
        self._inner = inner
        self._wiring = wiring

    def read(self, spec: SourceSpec, subject: Subject, *, as_of: Optional[str]) -> SourceOutcome:
        row = self._wiring.get(spec.key)
        if row is not None and row.action == "gate":
            return SourceOutcome(spec.key, "NOT_ASSESSED_LICENCE", row.reason)
        return self._inner.read(spec, subject, as_of=as_of)


def fix_next_step(line: str) -> str:
    """A rendered coverage line for a source gated by the wiring names the real next step: the base text points to the share-alike decision only."""
    if REASON_UNRESOLVED in line or REASON_SHARE_ALIKE in line:
        return line.split(" Next step: ")[0] + " " + NEXT_STEP_LICENCE
    return line


def relabel(output: S14Output, wiring: Mapping[str, WiringRow]) -> S14Output:
    """Apply `read_relabel` rows to an output: the class of each affected flag and resource row becomes the effective one, and class D is not persisted."""
    flags = list(output.flags)
    changed = False
    for index, flag in enumerate(flags):
        key = FLAG_SOURCE_KEYS.get(flag.source.name)
        row = wiring.get(key) if key else None
        if row is not None and row.action == "read_relabel" and row.effective_class in ("A", "B", "D"):
            flags[index] = flag_with(flag, licence_class=row.effective_class, persist=row.effective_class != "D")
            changed = True
    resources: list[Resource] = []
    by_resource = {SOURCES[k].resource_name: k for k in SOURCES}
    by_resource.update({EXT_SOURCES[k].resource_name: k for k in EXT_SOURCES})
    for res in output.resources:
        row = wiring.get(by_resource.get(res.name, ""))
        if row is not None and row.action == "read_relabel" and row.effective_class in ("A", "B", "D") and res.licence_class != row.effective_class:
            res = Resource(**{**res.model_dump(), "licence_class": row.effective_class})
            changed = True
        resources.append(res)
    return rebuild_output(output, flags=flags, resources=resources) if changed else output


def taint_violations(output: Mapping[str, Any], wiring: Optional[Mapping[str, WiringRow]] = None) -> list[str]:
    """Rules of S14 3 and of the wiring, checked on the dictionary form of an output. An empty list means none was broken.

    1. no flag has class C; 2. a class D flag is not persisted; 3. no share-alike panel statement is repeated inside a flag or the headline;
    4. no flag comes from a gated source; 5. no resource row is listed for a gated source.
    """
    problems: list[str] = []
    flags = output.get("flags", [])
    for flag in flags:
        if flag.get("licence_class") == "C":
            problems.append(f"{flag.get('id')}: a class C row is inside the flags")
        if flag.get("licence_class") == "D" and flag.get("persist"):
            problems.append(f"{flag.get('id')}: a class D flag is marked persistent")
    panel = output.get("share_alike_panel") or {}
    texts = [row.get("statement", "") for row in panel.get("rows", []) if row.get("statement")]
    visible = [f.get("statement", "") for f in flags] + [output.get("summary", {}).get("headline", "")]
    for text in texts:
        if any(text in shown for shown in visible):
            problems.append("a share-alike panel statement is repeated inside the flags or the headline")
    if wiring is not None:
        gated_names = {row.source for row in wiring.values() if row.action == "gate"}
        gated_keys = {key for key, row in wiring.items() if row.action == "gate"}
        for flag in flags:
            if FLAG_SOURCE_KEYS.get(flag.get("source", {}).get("name", "")) in gated_keys:
                problems.append(f"{flag.get('id')}: a flag comes from a source that the licence wiring gated")
        specs = {**SOURCES, **EXT_SOURCES}
        gated_only = {specs[k].resource_name for k in gated_keys} - {specs[k].resource_name for k in wiring if k not in gated_keys}
        for res in output.get("resources", []):
            if res.get("name") in gated_only:
                problems.append("a resource row is listed for a gated source")
        for cov in output.get("coverage", []):
            if cov.get("source") in gated_names and cov.get("status") == "ASSESSED":
                problems.append("a gated source has an assessed coverage row")
    return problems
