"""Age to HPO onset class (task IMP17, S19 backlog task 6).

S19 section 7 notes that a Phenopacket may give a disease onset as an age (an ISO 8601 duration, for example `P3M`) or a gestational age, not as an
HPO onset class, and that rule R05 (ONSET_UNKNOWN) therefore over-fires until a helper maps an age to a class. This module is that helper: it reads
the windows of the 22 HPO onset classes from `data/hpo_onset.yaml` (each row states its source and whether a limit's inclusive or exclusive reading is
the HPO definition's or a pick made here), and returns the most specific class that covers an age, with flags where the choice rests on a pick.

Rules of the mapping:
* An age after birth is compared only with classes of the `postnatal` domain, a gestational age only with the `gestational` domain; the three event
  classes (puerpural, perimenopausal, postmenopausal) have no age window and are never chosen from an age.
* Every class whose window covers the value is a candidate; a class that is an ancestor (in the table's own parent links) of another candidate is
  dropped; of what remains the narrowest window wins, ties by id, so the answer is deterministic.
* A value on the limit of a window is flagged `ON_BOUNDARY`: the answer there depends on a reading of the definition. A value inside a class that has
  named children, none of which covers it (15 to 16 years; 10 weeks 1 day to 10 weeks 6 days), gets `NO_NAMED_CHILD_COVERS` and the parent class.

`resolve_onset` takes a Phenopacket `TimeElement` (the `onset` of a disease) and handles `ontologyClass`, `age` and `gestationalAge`; other forms and a
missing onset are reported with a reason code. `not_yet_expected` compares a class window with an age, for SB5-04's use. Nothing here judges a patient:
it maps a number to a vocabulary term. `scan_store` counts how the onsets of a local, read-only Phenopacket Store folder resolve and copies nothing.
"""
from __future__ import annotations

import json
import re
import sys
from collections.abc import Mapping
from dataclasses import dataclass, field
from fractions import Fraction
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any, Literal, Optional, Union

from genoarch_schema import sha256_hex
from pydantic import Field, StrictInt, StringConstraints, ValidationError

from ._models import StrictModel, safe_error_paths
from .table import TableError, load_yaml_text

HpoId = Annotated[str, StringConstraints(pattern=r"^HP:[0-9]{7}$")]
DEFAULT_TABLE_PATH = Path(__file__).resolve().parent / "data" / "hpo_onset.yaml"
TABLE_FORMAT = "genoarch-onset-class-table/1"
MAX_AGE_YEARS = 130  # an age above this is refused as out of range (a pick, UNVERIFIED)
MAX_GESTATIONAL_WEEKS = 45  # a gestational age above this is refused (a pick, UNVERIFIED)
MAX_DURATION_CHARS = 40
STORE_ENV = "GENOARCH_PHENOPACKET_STORE_DIR"

Domain = Literal["postnatal", "gestational", "event"]
Unit = Literal["day", "week", "month", "year"]
Basis = Literal["definition", "pick"]
Kind = Literal["AGE", "GESTATIONAL_AGE", "ONTOLOGY_CLASS", "NONE", "UNSUPPORTED"]
Status = Literal["CLASSIFIED", "PASSED_THROUGH", "NOT_CLASSIFIABLE"]
Flag = Literal["ON_BOUNDARY", "NO_NAMED_CHILD_COVERS", "ID_NOT_AN_ONSET_CLASS"]
Reason = Literal["NO_ONSET", "AGE_NOT_PARSEABLE", "AGE_OUT_OF_RANGE", "GESTATIONAL_AGE_INVALID", "UNSUPPORTED_TIME_ELEMENT", "ID_NOT_AN_HPO_ID"]
UNIT_NAMES = ("day", "week", "month", "year")
_DURATION = re.compile(
    r"P(?:(?P<Y>[0-9]{1,6})Y)?(?:(?P<M>[0-9]{1,6})M)?(?:(?P<W>[0-9]{1,6})W)?(?:(?P<D>[0-9]{1,6})D)?"
    r"(?:T(?:(?P<h>[0-9]{1,6})H)?(?:(?P<m>[0-9]{1,6})M)?(?:(?P<s>[0-9]{1,6})S)?)?"
)


class OnsetInputError(ValueError):
    """An age or gestational age that cannot be read. The message is a reason code, never the value."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


# ---- the table ------------------------------------------------------------------------------------------------------------------
class BoundRow(StrictModel):
    value: StrictInt = Field(ge=0, le=100000)
    unit: Unit
    inclusive: bool


class ClassRow(StrictModel):
    id: HpoId
    label: Annotated[str, StringConstraints(pattern=r"^[A-Za-z][A-Za-z -]{2,60}$")]
    parents: list[HpoId] = Field(min_length=1, max_length=3)
    domain: Domain
    lower: Optional[BoundRow]
    upper: Optional[BoundRow]
    basis: Basis
    note: Annotated[str, StringConstraints(min_length=10, max_length=240)]


class TableDoc(StrictModel):
    format: Literal["genoarch-onset-class-table/1"]
    profile: Literal["hpo-onset-classes"]
    root: HpoId
    root_label: str
    sources: list[str] = Field(min_length=1)
    unverified: list[str] = Field(min_length=1)
    units: dict[Unit, Union[StrictInt, str]]
    classes: list[ClassRow] = Field(min_length=1)


@dataclass(frozen=True)
class OnsetClass:
    """One onset class with its window in days (`None` for an event class; an upper of `None` means open-ended)."""

    id: str
    label: str
    parents: tuple[str, ...]
    domain: str
    lower: Optional[Fraction]
    lower_inclusive: bool
    upper: Optional[Fraction]
    upper_inclusive: bool
    basis: str
    note: str

    def contains(self, value: Fraction) -> bool:
        """True when `value` (days) lies in the window; an event class contains nothing."""
        if self.lower is None:
            return False
        if value < self.lower or (value == self.lower and not self.lower_inclusive):
            return False
        if self.upper is None:
            return True
        return value < self.upper or (value == self.upper and self.upper_inclusive)

    @property
    def span(self) -> Optional[Fraction]:
        """Window width in days; None when open-ended or an event class."""
        return None if self.lower is None or self.upper is None else self.upper - self.lower

    @property
    def limits(self) -> tuple[Fraction, ...]:
        return tuple(x for x in (self.lower, self.upper) if x is not None)


@dataclass(frozen=True)
class OnsetTable:
    """The compiled class table: classes in file order, lookups by id, the unit lengths and a content digest."""

    classes: tuple[OnsetClass, ...]
    root: str
    unit_days: dict[str, Fraction]
    sources: tuple[str, ...]
    unverified: tuple[str, ...]
    digest: str
    by_id: dict[str, OnsetClass] = field(default_factory=dict)

    def get(self, class_id: str) -> Optional[OnsetClass]:
        return self.by_id.get(class_id)

    def ancestors(self, class_id: str) -> frozenset[str]:
        """All ancestors of a class inside the table (the root is included when reached)."""
        found: set[str] = set()
        stack = list(self.by_id[class_id].parents) if class_id in self.by_id else []
        while stack:
            parent = stack.pop()
            if parent in found:
                continue
            found.add(parent)
            if parent in self.by_id:
                stack.extend(self.by_id[parent].parents)
        return frozenset(found)

    def children(self, class_id: str) -> tuple[OnsetClass, ...]:
        return tuple(c for c in self.classes if class_id in c.parents)

    def domain_limits(self, domain: str) -> frozenset[Fraction]:
        return frozenset(x for c in self.classes if c.domain == domain for x in c.limits)


def _to_fraction(value: Union[int, str]) -> Fraction:
    try:
        return Fraction(value)
    except (ValueError, ZeroDivisionError) as exc:
        raise TableError([f"units: {value!r} is not a number"], "onset class table") from exc


def compile_onset_table(text: str) -> OnsetTable:
    """Parse and validate the table text; raises `TableError` listing every problem."""
    raw = load_yaml_text(text, "onset class table")
    try:
        doc = TableDoc.model_validate(raw)
    except ValidationError as exc:
        raise TableError([f"shape: {path}" for path in safe_error_paths(exc)], "onset class table") from exc
    problems: list[str] = []
    unit_days = {name: _to_fraction(value) for name, value in doc.units.items()}
    if set(unit_days) != set(UNIT_NAMES):
        problems.append("units: must define day, week, month and year")
    ids = [row.id for row in doc.classes]
    labels = [row.label for row in doc.classes]
    if len(set(ids)) != len(ids):
        problems.append("classes: duplicate id")
    if len(set(labels)) != len(labels):
        problems.append("classes: duplicate label")
    known = set(ids) | {doc.root}
    rows: list[OnsetClass] = []
    for row in doc.classes:
        where = f"class {row.id}"
        for parent in row.parents:
            if parent not in known:
                problems.append(f"{where}: parent {parent} is not in the table")
            if parent == row.id:
                problems.append(f"{where}: is its own parent")
        if row.domain == "event":
            if row.lower is not None or row.upper is not None:
                problems.append(f"{where}: an event class has no age window")
        elif row.lower is None:
            problems.append(f"{where}: an age class needs a lower limit")
        for bound in (row.lower, row.upper):
            if bound is not None and row.domain == "gestational" and bound.unit not in ("day", "week"):
                problems.append(f"{where}: gestational limits are in days or weeks")
        lower = None if row.lower is None else row.lower.value * unit_days.get(row.lower.unit, Fraction(0))
        upper = None if row.upper is None else row.upper.value * unit_days.get(row.upper.unit, Fraction(0))
        if row.lower is not None and row.upper is not None and lower is not None and upper is not None:
            if upper < lower or (upper == lower and not (row.lower.inclusive and row.upper.inclusive)):
                problems.append(f"{where}: the window is empty or reversed")
        rows.append(
            OnsetClass(
                id=row.id, label=row.label, parents=tuple(row.parents), domain=row.domain, lower=lower,
                lower_inclusive=bool(row.lower and row.lower.inclusive), upper=upper, upper_inclusive=bool(row.upper and row.upper.inclusive),
                basis=row.basis, note=row.note,
            )
        )
    by_id = {c.id: c for c in rows}
    for c in rows:  # a cycle would loop the ancestor walk
        seen: set[str] = set()
        stack = list(c.parents)
        while stack:
            parent = stack.pop()
            if parent == c.id:
                problems.append(f"class {c.id}: parent links form a cycle")
                break
            if parent in seen or parent not in by_id:
                continue
            seen.add(parent)
            stack.extend(by_id[parent].parents)
    if problems:
        raise TableError(problems, "onset class table")
    digest = "sha256:" + sha256_hex(doc)
    return OnsetTable(
        classes=tuple(rows), root=doc.root, unit_days=unit_days, sources=tuple(doc.sources), unverified=tuple(doc.unverified), digest=digest, by_id=by_id
    )


def load_onset_table(path: Union[str, Path]) -> OnsetTable:
    """Load a table file."""
    return compile_onset_table(Path(path).read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def default_onset_table() -> OnsetTable:
    """The table shipped with the package."""
    return load_onset_table(DEFAULT_TABLE_PATH)


# ---- reading ages ---------------------------------------------------------------------------------------------------------------
def parse_iso8601_duration(text: Any, *, table: Optional[OnsetTable] = None) -> Fraction:
    """An ISO 8601 duration such as `P3M`, `P1Y2M`, `P10D`, `PT6H` as a number of days (Fraction).

    Whole-number components only; no sign and no fractions. Raises `OnsetInputError` with the reason code `AGE_NOT_PARSEABLE` or `AGE_OUT_OF_RANGE`.
    """
    units = (table or default_onset_table()).unit_days
    if not isinstance(text, str) or len(text) > MAX_DURATION_CHARS:
        raise OnsetInputError("AGE_NOT_PARSEABLE")
    match = _DURATION.fullmatch(text)
    if match is None or text in ("P", "PT") or text.endswith("T"):
        raise OnsetInputError("AGE_NOT_PARSEABLE")
    parts = {key: int(value) for key, value in match.groupdict().items() if value is not None}
    if not parts:
        raise OnsetInputError("AGE_NOT_PARSEABLE")
    days = (
        parts.get("Y", 0) * units["year"] + parts.get("M", 0) * units["month"] + parts.get("W", 0) * units["week"] + parts.get("D", 0) * units["day"]
        + Fraction(parts.get("h", 0), 24) + Fraction(parts.get("m", 0), 24 * 60) + Fraction(parts.get("s", 0), 24 * 3600)
    )
    if days > MAX_AGE_YEARS * units["year"]:
        raise OnsetInputError("AGE_OUT_OF_RANGE")
    return Fraction(days)


def gestational_age_days(weeks: Any, days: Any = 0) -> int:
    """Gestational age as days (weeks times 7 plus days). Raises `OnsetInputError("GESTATIONAL_AGE_INVALID")` for a non-integer, a negative number,
    more than 6 days or more than 45 weeks."""
    for part in (weeks, days):
        if isinstance(part, bool) or not isinstance(part, int):
            raise OnsetInputError("GESTATIONAL_AGE_INVALID")
    if not (0 <= weeks <= MAX_GESTATIONAL_WEEKS and 0 <= days <= 6):
        raise OnsetInputError("GESTATIONAL_AGE_INVALID")
    return weeks * 7 + days


# ---- result ---------------------------------------------------------------------------------------------------------------------
class OnsetResolution(StrictModel):
    """What an onset value resolved to. `class_id` is the chosen HPO onset class (or the id passed through); `covering` lists every class whose window
    covers an age; `age_days` is the age as a number of days (a fraction such as `1461/4` when not whole)."""

    kind: Kind
    status: Status
    class_id: Optional[HpoId] = None
    label: Optional[str] = None
    covering: list[HpoId] = Field(default_factory=list)
    flags: list[Flag] = Field(default_factory=list)
    reason: Optional[Reason] = None
    age_days: Optional[str] = None
    basis: Optional[Basis] = None


def _days_text(value: Fraction) -> str:
    return str(value.numerator) if value.denominator == 1 else f"{value.numerator}/{value.denominator}"


def _not_classifiable(kind: str, reason: str) -> OnsetResolution:
    return OnsetResolution(kind=kind, status="NOT_CLASSIFIABLE", reason=reason)  # type: ignore[arg-type]


def _classify_days(value: Fraction, domain: str, kind: str, table: OnsetTable) -> OnsetResolution:
    covering = [c for c in table.classes if c.domain == domain and c.contains(value)]
    ids = {c.id for c in covering}
    candidates = [c for c in covering if not any(c.id in table.ancestors(other) for other in ids if other != c.id)]
    candidates.sort(key=lambda c: (c.span is None, c.span if c.span is not None else Fraction(0), c.id))
    chosen = candidates[0]
    flags: list[str] = []
    if value in table.domain_limits(domain):
        flags.append("ON_BOUNDARY")
    children = [c for c in table.children(chosen.id) if c.domain == domain]
    if children and not any(c.contains(value) for c in children):
        flags.append("NO_NAMED_CHILD_COVERS")
    return OnsetResolution(
        kind=kind, status="CLASSIFIED", class_id=chosen.id, label=chosen.label, covering=sorted(ids), flags=flags, age_days=_days_text(value),
        basis=chosen.basis,
    )  # type: ignore[arg-type]


def classify_age(iso8601duration: Any, *, table: Optional[OnsetTable] = None) -> OnsetResolution:
    """The most specific onset class for an age after birth given as an ISO 8601 duration. A value that cannot be read is NOT_CLASSIFIABLE with a reason."""
    onset_table = table or default_onset_table()
    try:
        value = parse_iso8601_duration(iso8601duration, table=onset_table)
    except OnsetInputError as exc:
        return _not_classifiable("AGE", exc.reason)
    return _classify_days(value, "postnatal", "AGE", onset_table)


def classify_gestational_age(weeks: Any, days: Any = 0, *, table: Optional[OnsetTable] = None) -> OnsetResolution:
    """The most specific onset class for a gestational age (weeks and days)."""
    onset_table = table or default_onset_table()
    try:
        total = gestational_age_days(weeks, days)
    except OnsetInputError as exc:
        return _not_classifiable("GESTATIONAL_AGE", exc.reason)
    return _classify_days(Fraction(total), "gestational", "GESTATIONAL_AGE", onset_table)


def resolve_onset(onset: Any, *, table: Optional[OnsetTable] = None) -> OnsetResolution:
    """Resolve the `onset` of a Phenopacket disease (a `TimeElement`): an ontology class is passed through, an age or a gestational age is classified.

    A missing onset gives NOT_CLASSIFIABLE with reason NO_ONSET; other forms (age range, timestamp, interval) give UNSUPPORTED_TIME_ELEMENT.
    """
    onset_table = table or default_onset_table()
    if onset is None or onset == {}:
        return _not_classifiable("NONE", "NO_ONSET")
    if not isinstance(onset, Mapping) or len(onset) != 1:
        return _not_classifiable("UNSUPPORTED", "UNSUPPORTED_TIME_ELEMENT")
    key, value = next(iter(onset.items()))
    if key == "ontologyClass":
        class_id = value.get("id") if isinstance(value, Mapping) else None
        if not (isinstance(class_id, str) and re.fullmatch(r"HP:[0-9]{7}", class_id)):
            return _not_classifiable("ONTOLOGY_CLASS", "ID_NOT_AN_HPO_ID")
        row = onset_table.get(class_id)
        return OnsetResolution(
            kind="ONTOLOGY_CLASS", status="PASSED_THROUGH", class_id=class_id, label=None if row is None else row.label,
            flags=[] if row is not None else ["ID_NOT_AN_ONSET_CLASS"],
        )
    if key == "age":
        return classify_age(value.get("iso8601duration") if isinstance(value, Mapping) else None, table=onset_table)
    if key == "gestationalAge":
        if not isinstance(value, Mapping):
            return _not_classifiable("GESTATIONAL_AGE", "GESTATIONAL_AGE_INVALID")
        return classify_gestational_age(value.get("weeks"), value.get("days", 0), table=onset_table)
    return _not_classifiable("UNSUPPORTED", "UNSUPPORTED_TIME_ELEMENT")


# ---- comparing a class window with an age ----------------------------------------------------------------------------------------
def not_yet_expected(class_id: str, age_days: Union[int, Fraction], *, table: Optional[OnsetTable] = None) -> Optional[bool]:
    """True when a patient aged `age_days` (after birth) is younger than the age at which the class's onset window opens, so a feature of that onset
    class would not be expected yet; False when the window has opened; None for an event class, an unknown class or a negative age.

    A gestational-domain class (before birth) has always opened for a patient after birth. The comparison says nothing about whether a feature is
    present: it only places an age against a window.
    """
    row = (table or default_onset_table()).get(class_id)
    if row is None or row.domain == "event" or age_days < 0:
        return None
    if row.domain == "gestational":
        return False
    age = Fraction(age_days)
    assert row.lower is not None
    return age < row.lower or (age == row.lower and not row.lower_inclusive)


def window_opens_at_days(class_id: str, *, table: Optional[OnsetTable] = None) -> Optional[Fraction]:
    """The age in days at which the window of a postnatal class opens (its lower limit); None for other classes."""
    row = (table or default_onset_table()).get(class_id)
    return row.lower if row is not None and row.domain == "postnatal" else None


# ---- a read-only Phenopacket Store sample -----------------------------------------------------------------------------------------
@dataclass
class StoreScan:
    """Counts from one pass over a Phenopacket Store folder. Only counts are kept; nothing from a record is copied."""

    files: int = 0
    unreadable: int = 0
    diseases: int = 0
    kinds: dict[str, int] = field(default_factory=dict)
    age_classified: int = 0
    age_not_classifiable: int = 0
    gestational_classified: int = 0
    gestational_not_classifiable: int = 0
    ontology_in_table: int = 0
    ontology_not_in_table: int = 0
    by_class: dict[str, int] = field(default_factory=dict)
    flags: dict[str, int] = field(default_factory=dict)
    reasons: dict[str, int] = field(default_factory=dict)


_KIND_NAMES = {"NONE": "none", "UNSUPPORTED": "unsupported", "AGE": "age", "GESTATIONAL_AGE": "gestationalAge", "ONTOLOGY_CLASS": "ontologyClass"}


def _bump(counter: dict[str, int], key: str) -> None:
    counter[key] = counter.get(key, 0) + 1


def scan_store(root: Union[str, Path], *, limit: Optional[int] = None, table: Optional[OnsetTable] = None) -> StoreScan:
    """Resolve the `diseases[].onset` of every `*/*.json` file under `root` (read-only) and count the outcomes. `limit` stops after that many files."""
    onset_table = table or default_onset_table()
    scan = StoreScan()
    for path in sorted(Path(root).glob("*/*.json")):
        if limit is not None and scan.files >= limit:
            break
        scan.files += 1
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            scan.unreadable += 1
            continue
        diseases = doc.get("diseases", []) if isinstance(doc, dict) else []
        for disease in diseases if isinstance(diseases, list) else []:
            scan.diseases += 1
            onset = disease.get("onset") if isinstance(disease, dict) else None
            result = resolve_onset(onset, table=onset_table)
            _bump(scan.kinds, _KIND_NAMES[result.kind])
            if result.kind == "ONTOLOGY_CLASS":
                if result.flags:
                    scan.ontology_not_in_table += 1
                else:
                    scan.ontology_in_table += 1
            elif result.kind in ("AGE", "GESTATIONAL_AGE"):
                if result.status == "CLASSIFIED":
                    if result.kind == "AGE":
                        scan.age_classified += 1
                    else:
                        scan.gestational_classified += 1
                    _bump(scan.by_class, str(result.class_id))
                    for flag in result.flags:
                        _bump(scan.flags, flag)
                else:
                    if result.kind == "AGE":
                        scan.age_not_classifiable += 1
                    else:
                        scan.gestational_not_classifiable += 1
                    _bump(scan.reasons, str(result.reason))
    scan.kinds = dict(sorted(scan.kinds.items()))
    scan.by_class = dict(sorted(scan.by_class.items()))
    scan.flags = dict(sorted(scan.flags.items()))
    scan.reasons = dict(sorted(scan.reasons.items()))
    return scan


def format_scan(scan: StoreScan) -> str:
    """The scan as plain text, one fact per line, in a fixed order."""
    lines = [
        f"files read: {scan.files} (unreadable: {scan.unreadable})",
        f"disease records: {scan.diseases}",
        "onset forms: " + (", ".join(f"{key}={value}" for key, value in scan.kinds.items()) or "none"),
        f"age onsets classified: {scan.age_classified}; not classifiable: {scan.age_not_classifiable}",
        f"gestational-age onsets classified: {scan.gestational_classified}; not classifiable: {scan.gestational_not_classifiable}",
        f"ontology-class onsets that are one of the 22 onset classes: {scan.ontology_in_table}; other ids: {scan.ontology_not_in_table}",
        "classified by class: " + (", ".join(f"{key}={value}" for key, value in scan.by_class.items()) or "none"),
        "flags: " + (", ".join(f"{key}={value}" for key, value in scan.flags.items()) or "none"),
        "not classifiable by reason: " + (", ".join(f"{key}={value}" for key, value in scan.reasons.items()) or "none"),
    ]
    return "\n".join(lines) + "\n"


def main(argv: Optional[list[str]] = None) -> int:
    """Command line entry: `python -m genoarch_intake.onset STORE_DIR` prints the counts for a local Phenopacket Store folder (read-only)."""
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 1:
        print("usage: python -m genoarch_intake.onset STORE_DIR", file=sys.stderr)
        return 2
    sys.stdout.write(format_scan(scan_store(args[0])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "DEFAULT_TABLE_PATH", "MAX_AGE_YEARS", "MAX_GESTATIONAL_WEEKS", "STORE_ENV", "OnsetClass", "OnsetInputError", "OnsetResolution", "OnsetTable", "StoreScan",
    "classify_age", "classify_gestational_age", "compile_onset_table", "default_onset_table", "gestational_age_days", "load_onset_table", "not_yet_expected",
    "format_scan", "main", "parse_iso8601_duration", "resolve_onset", "scan_store", "window_opens_at_days",
]
