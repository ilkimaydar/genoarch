"""SB9-03: the fail-closed licence gate over `resources[]` and the gene-only egress guard (LICENCE L02A-11 and L02A-01; OD-018, OD-031, OD-002).

IMP39 built the `resources[]` shape, the class letters and a checker for an egress LOG after the fact. This module adds the two guards in front:

* `gate_resources`: for each `resources[]` item it works out the class this package allows, from two readings (the class SB9 section 3 states and the
  class of the platform register row) and takes the STRICTER one (interface theme TH09: the register wins until the owner decides). A source whose
  register row is a candidate (terms unread) is class D and request-scoped under OD-031 (a). gnomAD values are class C under OD-018 (a). A resource that
  declares a looser class than the gate allows, or has no reading at all, blocks the gate. Every reading stays UNVERIFIED: no terms page was read here.
* `EgressGuard`: decides, for one would-be request, whether it may leave. Only a gene id and a disease id (and a page size) may be sent, to an allowed
  host, at least 0.5 s after the previous request (SB9 sections 3 and X8). A variant string, a case id, a phenotype term, an identifier-shaped value or
  a controlled-access source name is refused and the answer names the class, never the value. Time is passed in, so the guard is deterministic.
  It opens no connection; it is meant to stand in front of a transport.

Values derived from a class C or D source are request-scoped and never persisted (OD-002 default).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Sequence

from genoarch_schema import identifier_shape
from genoarch_target import lint, vocab
from genoarch_target import resources as target_resources
from genoarch_target.models import DISEASE_PATTERN, ENSEMBL_PATTERN

from .settings import DEFAULT_SETTINGS, DecisionSettings, assumptions

ORDER = {"A": 0, "B": 1, "C": 2, "D": 3}
GNOMAD_READING = "gnomad_via_open_targets"
CASE_ID = re.compile(r"^case_[0-9a-z]{8,26}$")  # the shipped CaseId form (genoarch_schema)
PHENOTYPE_TERM = re.compile(r"\bHP:[0-9]{7}\b")
GENE = re.compile(ENSEMBL_PATTERN)
DISEASE = re.compile(DISEASE_PATTERN)
CONTROLLED = re.compile(r"\b(?:" + "|".join(re.escape(n) for n in vocab.CONTROLLED_ACCESS_NAMES) + r")\b", re.I)


def fold(letter: str) -> str:
    """The register's `U` (unresolved) is folded into D, as S09 section 3 has four classes."""
    return "D" if letter == "U" else letter


@dataclass(frozen=True)
class Reading:
    """One licence reading, copied from a fixture. It is never a verdict: `status` is always UNVERIFIED in this package."""

    key: str
    register_id: str
    spec_class: str
    register_class: str
    register_status: str
    status: str = "UNVERIFIED"


def load_readings(doc: Mapping[str, Any]) -> dict[str, Reading]:
    """Readings from a fixture document (`readings` list). A document without the SYNTHETIC notice or with a class outside A to D and U is refused."""
    if doc.get("synthetic_notice") != "SYNTHETIC, not a real person":
        raise ValueError("a readings fixture carries the synthetic notice")
    out: dict[str, Reading] = {}
    for row in doc["readings"]:
        if row["spec_class"] not in ORDER or fold(row["register_class"]) not in ORDER:
            raise ValueError("a reading class is one of A, B, C, D or U")
        out[row["reading_id"]] = Reading(row["reading_id"], row["register_id"], row["spec_class"], row["register_class"], row["register_status"])
    return out


def gate_class(reading: Reading | None, settings: DecisionSettings = DEFAULT_SETTINGS) -> str:
    """The class this package allows for a source: the stricter of the two readings, D when its terms are unread (OD-031 a), C for gnomAD (OD-018 a).
    `refused` under OD-031 (c). No reading at all is D (fail closed)."""
    if reading is None:
        return "D"
    letter = max(fold(reading.spec_class), fold(reading.register_class), key=ORDER.__getitem__)
    if reading.register_status == "CANDIDATE":  # terms unread
        if settings.od_031 == "c":
            return "refused"
        letter = "D"
    if reading.key == GNOMAD_READING:
        letter = max(letter, "C", key=ORDER.__getitem__) if settings.od_018 == "a" else fold(reading.spec_class)
    return letter


def persistable(letter: str, settings: DecisionSettings = DEFAULT_SETTINGS) -> bool:
    """Only class A and B may be stored; C and D values are request-scoped unless the caller chose to persist (OD-002)."""
    return letter in ("A", "B") or (letter in ("C", "D") and settings.od_002 == "persist")


def gate_resources(
    resources: Sequence[Mapping[str, Any]],
    readings: Mapping[str, Reading],
    key_of: Mapping[str, str],
    settings: DecisionSettings = DEFAULT_SETTINGS,
) -> dict[str, Any]:
    """The licence gate block. `key_of` maps a resource name in `resources[]` to the key of its reading. The gate is `blocked` when any resource declares
    a class looser than the allowed one, has no reading, or is refused; the block never makes a class looser than the item declared."""
    rows = []
    for res in resources:
        reading = readings.get(key_of.get(res["name"], ""))
        allowed = gate_class(reading, settings)
        declared = res["licence_class"]
        if reading is None:
            verdict = "no_reading"
        elif allowed == "refused":
            verdict = "refused"
        elif ORDER[declared] < ORDER[allowed]:
            verdict = "declared_looser_than_gate"
        else:
            verdict = "ok"
        rows.append(
            {
                "name": res["name"],
                "declared_class": declared,
                "gate_class": allowed,
                "request_scoped": allowed in ("C", "D", "refused") and not persistable(allowed, settings),
                "verdict": verdict,
                "reading_status": reading.status if reading else None,
            }
        )
    block = {
        "block": "licence_gate",
        "gate": "pass" if rows and all(r["verdict"] == "ok" for r in rows) else "blocked",
        "rows": rows,
        "assumptions": assumptions(settings, "OD-002", "OD-018", "OD-031"),
    }
    if not rows:
        block["reason"] = "no_resources"  # an empty resources[] is a missing input, never a pass: the gate fails closed (VER22-016)
    return block


def persistence_plan(
    resources: Sequence[Mapping[str, Any]],
    readings: Mapping[str, Reading],
    key_of: Mapping[str, str],
    derived: Iterable[tuple[str, str]] = (),
    settings: DecisionSettings = DEFAULT_SETTINGS,
) -> list[dict[str, Any]]:
    """What may be stored: `genoarch_target.resources.store_manifest` run with the gate's classes instead of the declared ones, so a derived value
    (name, source resource) inherits the stricter class."""
    gated = [{**res, "licence_class": fold(gate_class(readings.get(key_of.get(res["name"], "")), settings)).replace("refused", "D")} for res in resources]
    plan = target_resources.store_manifest(gated, derived)
    for item in plan:
        item["persisted"] = persistable(item["licence_class"], settings)
    return plan


@dataclass(frozen=True)
class EgressDecision:
    allowed: bool
    reasons: tuple[str, ...]
    variable_classes: tuple[str, ...] = ()


@dataclass
class EgressGuard:
    """Decides whether one request may leave. Stateful only in the time of the last allowed request; deterministic because `t` is passed in."""

    hosts: tuple[str, ...] = vocab.EGRESS_HOSTS
    variables: tuple[str, ...] = vocab.EGRESS_VARIABLES
    min_spacing_s: float = vocab.EGRESS_MIN_SPACING_S
    log: list[dict[str, Any]] = field(default_factory=list)
    _last: float | None = None

    def _value_class(self, name: str, value: Any) -> str | None:
        """The class of a refused variable value (never the value itself), or None when the value is acceptable for its variable."""
        text = str(value)
        if PHENOTYPE_TERM.search(text):
            return "phenotype_term"
        if CASE_ID.match(text):
            return "case_id"
        if lint.VARIANT_STRING.search(text):
            return "variant_string"
        if identifier_shape(text, digit_runs=False, phone=False) is not None:  # an Ensembl id has eleven digits: the digit-run test would refuse it
            return "identifier_shaped"
        if name == "ensemblId" and not (isinstance(value, str) and GENE.match(value)):
            return "not_a_gene_id"
        if name == "efoId" and not (isinstance(value, str) and DISEASE.match(value)):
            return "not_a_disease_id"
        if name == "size" and (isinstance(value, bool) or not isinstance(value, int) or value < 1):
            return "not_a_page_size"
        return None

    def check(self, host: str, op: str, variables: Mapping[str, Any], t: float) -> EgressDecision:
        """One decision. An allowed request is appended to `log` in the shape that `genoarch_target.resources.check_egress` reads."""
        reasons: list[str] = []
        classes: list[str] = []
        if host not in self.hosts:
            reasons.append("host_not_on_allow_list")
        if CONTROLLED.search(f"{host} {op}"):
            reasons.append("controlled_access_source")
        for name in sorted(variables):
            if name not in self.variables:
                reasons.append(f"variable_not_allowed:{name}")
                continue
            found = self._value_class(name, variables[name])
            if found:
                reasons.append(f"value_refused:{name}")
                classes.append(found)
        if self._last is not None and t - self._last < self.min_spacing_s - 1e-9:
            reasons.append("spacing_below_minimum")
        if reasons:
            return EgressDecision(False, tuple(reasons), tuple(classes))
        self._last = t
        self.log.append({"t": t, "host": host, "op": op, "vars": dict(variables)})
        return EgressDecision(True, ())

    def schedule(self, count: int, start: float = 0.0) -> list[float]:
        """Times for `count` requests that satisfy the spacing rule, starting at `start`."""
        return [round(start + i * self.min_spacing_s, 6) for i in range(count)]


__all__ = [
    "GNOMAD_READING",
    "EgressDecision",
    "EgressGuard",
    "Reading",
    "fold",
    "gate_class",
    "gate_resources",
    "load_readings",
    "persistable",
    "persistence_plan",
]
