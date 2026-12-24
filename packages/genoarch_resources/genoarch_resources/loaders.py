"""Load register files into ``Resource`` rows, with validation errors that name the file, the row and the column.

Three layouts are recognised from the header row:

* ``l02a``: the licence register of data resources (columns ``licence_or_terms`` and ``verdict``);
* ``l02b``: the licence register of models and services (columns ``licence_name`` and ``verdict``);
* ``register``: the dataset-register layout of ``_BRIEF_datasets.md`` (``dataset_id``, ``name``, ... ``verified_by``).

Column names are compared after normalisation, a few synonyms are accepted (see ``_FIELDS``), and columns the loader does not
know are kept, unchanged, in ``Resource.extra``. A loader never invents a value: an invalid cell is reported and the field
takes its most restrictive value (unknown licence, unknown cost, status CANDIDATE).
"""

import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple, Type, TypeVar
from urllib.parse import urlsplit

from pydantic import ValidationError

from .enums import CommercialUse, Cost, DatedReleases, Kind, LicenceClass, ReachableVia, Status, Tri, _StrEnum
from .errors import ValidationIssue
from .hygiene import scan_text
from .l02_map import Override, derive, load_overrides
from .models import Pin, Resource, check_url
from .tsv import TsvTable, read_tsv

DIALECT_L02A = "l02a"
DIALECT_L02B = "l02b"
DIALECT_REGISTER = "register"

_E = TypeVar("_E", bound=_StrEnum)
_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_URL_TOKEN = re.compile(r"https?://[^\s;,<>\"']+", re.IGNORECASE)
_PLACEHOLDER = re.compile(r"^(?:not\b.*|none|n/?a|unknown|unverified|tbd|-+)$", re.IGNORECASE)
_BARE_HOST = re.compile(r"^(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,24}(?::\d{1,5})?(?:/\S*)?$")
_LIST_SEP = re.compile(r"[+,;|/\s]+")

# Target field -> accepted normalised column names, in priority order (dataset-register layout).
_FIELDS: Dict[str, Tuple[str, ...]] = {
    "id": ("dataset_id", "id", "resource_id"),
    "name": ("name", "resource", "item", "title"),
    "kind": ("kind", "type"),
    "provider": ("provider", "publisher"),
    "component": ("component",),
    "series": ("series",),
    "release_or_version": ("release_or_version", "release", "version"),
    "release_date": ("release_date", "released", "date_released"),
    "description": ("what_it_is", "description"),
    "stage_fed": ("stage_fed", "stages"),
    "used_by": ("used_by",),
    "size": ("size",),
    "licence": ("licence", "license"),
    "licence_class": ("licence_class", "license_class"),
    "cost": ("cost",),
    "commercial_use": ("commercial_use", "commercial"),
    "redistribution": ("redistribution",),
    "access_route": ("access_route", "access"),
    "landing_url": ("landing_url", "url"),
    "evidence_url": ("licence_evidence_url", "license_evidence_url", "evidence_url"),
    "evidence_note": ("evidence_note", "notes", "note"),
    "reachable_from_shell": ("reachable_from_shell",),
    "reachable_via": ("reachable_via",),
    "dated_releases": ("dated_releases",),
    "known_issues": ("known_issues",),
    "status": ("status",),
    "verified_on": ("verified_on",),
    "verified_by": ("verified_by",),
    "pins": ("pins",),
}
_REQUIRED_FATAL = ("id", "name")
_REQUIRED_FAIL_CLOSED = ("licence", "licence_class", "cost", "commercial_use", "status")

_L02A_FIELDS = {
    "id": "id",
    "name": "resource",
    "component": "component",
    "evidence_url": "primary_url",
    "verified_on": "date_read",
    "evidence_grade": "evidence_grade",
    "licence": "licence_or_terms",
    "redistribution": "derived_data_obligation",
    "evidence_note": "notes",
}
_L02B_FIELDS = {
    "id": "id",
    "name": "item",
    "component": "component",
    "evidence_url": "url_read",
    "verified_on": "date_read",
    "licence": "licence_name",
    "access_route": "hosted_or_self_hosted",
    "evidence_note": "notes",
}


@dataclass(frozen=True)
class SourceInfo:
    """Which file a register was loaded from: base name, sha256 of its bytes, layout and number of rows loaded."""

    file: str
    sha256: str
    dialect: str
    rows: int


@dataclass
class LoadResult:
    """Rows and problems from one file. ``source`` is None when the file could not be read at all."""

    resources: List[Resource] = field(default_factory=list)
    issues: List[ValidationIssue] = field(default_factory=list)
    source: Optional[SourceInfo] = None


def detect_dialect(columns: Sequence[str]) -> str:
    """Pick the layout from normalised column names."""
    names = set(columns)
    if "licence_or_terms" in names and "verdict" in names:
        return DIALECT_L02A
    if "licence_name" in names and "verdict" in names:
        return DIALECT_L02B
    return DIALECT_REGISTER


def first_url(cell: str) -> Optional[str]:
    """The first http(s) URL in a cell such as ``https://x.org/a (note) ; https://y.org``, or None."""
    match = _URL_TOKEN.search(cell)
    if match is None:
        return None
    url = match.group(0).rstrip(".:")
    if url.endswith(")") and "(" not in url:
        url = url[:-1]
    return url


def parse_iso_date(raw: str) -> date:
    """Parse ``YYYY-MM-DD`` only (the same on every Python version); raise ``ValueError`` otherwise."""
    if not _ISO_DATE.match(raw):
        raise ValueError(f"{raw!r} is not a date in YYYY-MM-DD form")
    try:
        return date.fromisoformat(raw)
    except ValueError as exc:
        raise ValueError(f"{raw!r} is not a real calendar date ({exc})") from None


def parse_pins(raw: str) -> List[Pin]:
    """Parse ``path|sha256|size`` or ``path|sha256|size|url`` entries separated by semicolons.

    A pin URL must be plain http(s) with no query string or fragment: a signed link keeps its secret in the query, and a register file
    is committed to a repository (pass a signed URL to the fetch call instead). Raises ``ValueError`` naming the bad entry.
    """
    pins: List[Pin] = []
    for entry in (part.strip() for part in raw.split(";")):
        if not entry:
            continue
        pieces = [piece.strip() for piece in entry.split("|")]
        if len(pieces) not in (3, 4):
            raise ValueError(f"pin entry {entry!r} must be path|sha256|size or path|sha256|size|url")
        path, digest, size = pieces[:3]
        url: Optional[str] = None
        if len(pieces) == 4:
            url = pieces[3]
            if not url:
                raise ValueError(f"pin entry {entry!r} ends with | but gives no url")
            parts = urlsplit(url)
            if parts.query or parts.fragment:
                raise ValueError("a pin url must not carry a query string or fragment (a signed link keeps its secret there); pass such a URL when fetching")
        if not size.isdigit():
            raise ValueError(f"pin size {size!r} must be a whole number of bytes")
        try:
            pins.append(Pin(path=path, sha256=digest, size=int(size), url=url))
        except ValidationError as exc:
            raise ValueError(f"pin entry {entry!r}: {exc.errors()[0]['msg']}") from None
    return pins


class _Row:
    """Parsing context for one row: collects issues with file and row filled in."""

    def __init__(self, table: TsvTable, number: int, cells: Tuple[str, ...], issues: List[ValidationIssue]) -> None:
        self.table = table
        self.number = number
        self.values: Dict[str, str] = dict(zip(table.columns, cells))
        self.issues = issues
        self.failed = False
        self.as_written: Dict[str, str] = {}

    def error(self, column: str, message: str) -> None:
        self.issues.append(ValidationIssue(self.table.file, self.number, column, message))
        self.failed = True

    def warn(self, column: str, message: str) -> None:
        self.issues.append(ValidationIssue(self.table.file, self.number, column, message, "warning"))

    def enum(self, column: str, enum_cls: Type[_E], default: _E) -> _E:
        """Parse an enumeration cell. A blank or invalid cell gives the fail-closed ``default`` (an invalid one is also reported)."""
        raw = self.values.get(column, "")
        if not raw:
            return default
        try:
            return enum_cls.parse(raw)
        except ValueError as exc:
            self.error(column, str(exc))
            return default

    def enum_opt(self, column: str, enum_cls: Type[_E]) -> Optional[_E]:
        """Parse an optional enumeration cell: blank or absent gives None, an invalid value is reported and gives None."""
        raw = self.values.get(column, "")
        if not raw:
            return None
        try:
            return enum_cls.parse(raw)
        except ValueError as exc:
            self.error(column, str(exc))
            return None

    def date(self, column: str) -> Optional[date]:
        raw = self.values.get(column, "")
        if not raw:
            return None
        try:
            return parse_iso_date(raw)
        except ValueError as exc:
            self.error(column, str(exc))
            return None

    def url(self, column: str, *, allow_annotation: bool) -> Optional[str]:
        """A URL cell.

        A blank cell or a placeholder such as ``not located`` gives None. A bare host, with or without a note after it
        (``example.org/data (as written in the paper)``), has no scheme to trust: no URL is guessed, a warning is recorded and the cell text
        is kept in ``extra``. Otherwise the cell must hold one http(s) URL (with ``allow_annotation`` the first URL in the cell is taken);
        anything else, including a scheme other than http(s) or embedded credentials, is an error.
        """
        raw = self.values.get(column, "")
        if not raw or _PLACEHOLDER.match(raw):
            return None
        words = raw.split()
        if words and "://" not in raw and _BARE_HOST.match(words[0]):
            self.as_written[f"{column} (as written)"] = raw
            self.warn(column, f"{raw[:60]!r} has no http:// or https:// scheme, so no URL was recorded; the text is kept in extra")
            return None
        candidate = first_url(raw) if allow_annotation else raw
        if candidate is None:
            self.error(column, f"{raw[:60]!r} contains no http(s) URL and is not a placeholder such as 'not located'")
            return None
        try:
            return check_url(candidate)
        except ValueError as exc:
            self.error(column, f"{exc} ({candidate[:60]!r})")
            return None

    def text(self, column: str) -> Optional[str]:
        return self.values.get(column) or None

    def via(self, column: str) -> Tuple[ReachableVia, ...]:
        """``reachable_via``: one or several values joined by + , ; | or space (``API+COLAB``)."""
        raw = self.values.get(column, "")
        found: List[ReachableVia] = []
        for token in (t for t in _LIST_SEP.split(raw) if t):
            try:
                member = ReachableVia.parse(token)
            except ValueError as exc:
                self.error(column, str(exc))
                continue
            if member not in found:
                found.append(member)
        return tuple(found)


def _hygiene(row: _Row) -> None:
    for column, cell in row.values.items():
        for kind in scan_text(cell):
            row.error(column, f"cell contains a {kind}; registers must not hold personal identifiers or credentials")


def _extra(row: _Row, used: Sequence[str]) -> Dict[str, str]:
    """Cells of columns no field reads, plus URL cells kept as written (their keys hold spaces, so they cannot clash with a column name)."""
    skip = set(used)
    extra = {column: cell for column, cell in row.values.items() if column not in skip and cell}
    extra.update(row.as_written)
    return extra


def _build(row: _Row, kwargs: Dict[str, object], columns: Dict[str, str]) -> Optional[Resource]:
    """Validate ``kwargs`` with the model; map any model error back to the source column and report it."""
    if row.failed:
        return None
    try:
        return Resource(**kwargs)  # type: ignore[arg-type]
    except ValidationError as exc:
        for err in exc.errors():
            fld = str(err["loc"][0]) if err["loc"] else "*"
            row.error(columns.get(fld, fld), str(err["msg"]))
        return None


def _consistency(resource: Resource, row: _Row, columns: Dict[str, str]) -> None:
    if resource.status is Status.VERIFIED_OPEN:
        if resource.licence_class is LicenceClass.UNKNOWN:
            row.warn(columns.get("licence_class", "licence_class"), "status is VERIFIED_OPEN but the licence class is UNKNOWN")
        if resource.evidence_url is None:
            row.warn(columns.get("evidence_url", "evidence_url"), "status is VERIFIED_OPEN but no evidence URL is recorded")
        if resource.verified_on is None:
            row.warn(columns.get("verified_on", "verified_on"), "status is VERIFIED_OPEN but verified_on is empty")


def _register_layout(table: TsvTable, issues: List[ValidationIssue]) -> Tuple[Dict[str, str], bool]:
    """Resolve which source column feeds each field. The second value is False when the file cannot be loaded."""
    colmap: Dict[str, str] = {}
    for fld, names in _FIELDS.items():
        for name in names:
            if name in table.columns:
                colmap[fld] = name
                break
    usable = True
    for fld in _REQUIRED_FATAL:
        if fld not in colmap:
            issues.append(ValidationIssue(table.file, 1, fld, f"required column is missing (accepted names: {', '.join(_FIELDS[fld])})"))
            usable = False
    for fld in _REQUIRED_FAIL_CLOSED:
        if fld not in colmap:
            issues.append(ValidationIssue(table.file, 1, fld, f"required column is missing (accepted names: {', '.join(_FIELDS[fld])})"))
    return colmap, usable


def _row_register(row: _Row, colmap: Dict[str, str]) -> Optional[Resource]:
    def cell(fld: str) -> str:
        return row.values.get(colmap.get(fld, ""), "")

    def source(fld: str) -> str:
        return colmap.get(fld, fld)

    rid = cell("id")
    if not rid:
        row.error(source("id"), "id must not be empty")
        return None
    if not cell("name"):
        row.error(source("name"), "name must not be empty")
    for fld in ("licence", "licence_class", "cost", "commercial_use", "status"):
        if fld in colmap and not cell(fld):
            row.error(source(fld), "must not be empty (write UNVERIFIED, UNKNOWN or CANDIDATE when not known)")
    landing_url = row.url(source("landing_url"), allow_annotation=False) if "landing_url" in colmap else None
    evidence_url = row.url(source("evidence_url"), allow_annotation=False) if "evidence_url" in colmap else None
    kwargs: Dict[str, object] = {
        "id": rid,
        "name": cell("name") or rid,
        "kind": row.enum(source("kind"), Kind, Kind.DATA),
        "provider": cell("provider") or None,
        "component": cell("component") or None,
        "series": cell("series") or None,
        "release_or_version": cell("release_or_version") or None,
        "release_date": row.date(source("release_date")) if "release_date" in colmap else None,
        "description": cell("description") or None,
        "stage_fed": cell("stage_fed") or None,
        "used_by": cell("used_by") or None,
        "size": cell("size") or None,
        "licence": cell("licence") or "UNVERIFIED",
        "licence_class": row.enum(source("licence_class"), LicenceClass, LicenceClass.UNKNOWN),
        "cost": row.enum(source("cost"), Cost, Cost.UNKNOWN),
        "commercial_use": row.enum(source("commercial_use"), CommercialUse, CommercialUse.UNKNOWN),
        "redistribution": cell("redistribution") or None,
        "access_route": cell("access_route") or None,
        "landing_url": landing_url,
        "evidence_url": evidence_url,
        "evidence_note": cell("evidence_note") or None,
        "reachable_from_shell": row.enum_opt(source("reachable_from_shell"), Tri),
        "reachable_via": row.via(source("reachable_via")),
        "dated_releases": row.enum_opt(source("dated_releases"), DatedReleases),
        "known_issues": cell("known_issues") or None,
        "status": row.enum(source("status"), Status, Status.CANDIDATE),
        "verified_on": row.date(source("verified_on")) if "verified_on" in colmap else None,
        "verified_by": cell("verified_by") or None,
        "source_file": row.table.file,
        "source_row": row.number,
        "extra": _extra(row, list(colmap.values())),
    }
    if cell("pins"):
        try:
            kwargs["pins"] = tuple(parse_pins(cell("pins")))
        except ValueError as exc:
            row.error(source("pins"), str(exc))
    resource = _build(row, kwargs, colmap)
    if resource is not None:
        _consistency(resource, row, colmap)
    return resource


def _row_l02(row: _Row, dialect: str, overrides: Dict[str, Override]) -> Optional[Resource]:
    fields = _L02A_FIELDS if dialect == DIALECT_L02A else _L02B_FIELDS
    rid = row.text(fields["id"])
    if not rid:
        row.error(fields["id"], "id must not be empty")
        return None
    verdict = row.values.get("verdict", "").upper()
    local_issues: List[ValidationIssue] = []
    derived = derive(
        dialect=dialect,
        file=row.table.file,
        row=row.number,
        rid=rid,
        verdict=verdict,
        grade=row.values.get("evidence_grade") if dialect == DIALECT_L02A else None,
        licence_text=row.values.get(fields["licence"], ""),
        commercial_raw=row.values.get("commercial_use", ""),
        hosted=row.values.get("hosted_or_self_hosted", ""),
        override=overrides.get(rid),
        issues=local_issues,
    )
    for issue in local_issues:
        row.issues.append(issue)
        if issue.severity == "error":
            row.failed = True
    grade = row.values.get("evidence_grade") or None
    if dialect == DIALECT_L02A and grade not in (None, "A", "B", "C"):
        row.error("evidence_grade", f"{grade!r} is not A, B or C")
        grade = None
    evidence_url = row.url(fields["evidence_url"], allow_annotation=True)
    commercial_key = "commercial_use_as_recorded"
    extra = _extra(row, list(fields.values()))
    if "commercial_use" in extra:
        extra[commercial_key] = extra.pop("commercial_use")
    kwargs: Dict[str, object] = {
        "id": rid,
        "name": row.text(fields["name"]) or rid,
        "kind": derived.kind,
        "component": row.text(fields["component"]),
        "licence": row.text(fields["licence"]) or "UNVERIFIED",
        "licence_class": derived.licence_class,
        "cost": derived.cost,
        "commercial_use": derived.commercial_use,
        "redistribution": row.text(fields["redistribution"]) if "redistribution" in fields else None,
        "access_route": row.text(fields["access_route"]) if "access_route" in fields else None,
        "evidence_url": evidence_url,
        "evidence_note": row.text(fields["evidence_note"]),
        "evidence_grade": grade,
        "status": derived.status,
        "verified_on": row.date(fields["verified_on"]),
        "verified_by": "L02A" if dialect == DIALECT_L02A else "L02B",
        "source_file": row.table.file,
        "source_row": row.number,
        "extra": extra,
    }
    columns = dict(fields)
    columns["licence_class"] = "verdict"
    columns["commercial_use"] = "commercial_use"
    columns["status"] = "verdict"
    resource = _build(row, kwargs, columns)
    if resource is not None:
        _consistency(resource, row, columns)
    return resource


def load_file(path: Path, *, dialect: Optional[str] = None, overrides: Optional[Dict[str, Override]] = None) -> LoadResult:
    """Load one register file. Problems are returned in ``issues``; nothing is raised for the content of the file.

    ``overrides`` default to the packaged ``data/l02_overrides.tsv`` and are used only for the L02A and L02B layouts.
    """
    result = LoadResult()
    table, issues = read_tsv(path)
    result.issues.extend(issues)
    if table is None:
        return result
    chosen = dialect or detect_dialect(table.columns)
    colmap: Dict[str, str] = {}
    if chosen == DIALECT_REGISTER:
        colmap, usable = _register_layout(table, result.issues)
        if not usable:
            return result
    else:
        wanted = _L02A_FIELDS if chosen == DIALECT_L02A else _L02B_FIELDS
        missing = [name for name in list(wanted.values()) + ["verdict"] if name not in table.columns]
        for name in missing:
            result.issues.append(ValidationIssue(table.file, 1, name, "required column is missing"))
        if missing:
            return result
        if overrides is None:
            overrides, found = load_overrides()
            result.issues.extend(found)

    seen: Dict[str, int] = {}
    for number, cells in table.rows:
        row = _Row(table, number, cells, result.issues)
        _hygiene(row)
        resource = _row_register(row, colmap) if chosen == DIALECT_REGISTER else _row_l02(row, chosen, overrides or {})
        if resource is None:
            continue
        if resource.id in seen:
            result.issues.append(ValidationIssue(table.file, number, "id", f"{resource.id} repeats row {seen[resource.id]} of the same file"))
            continue
        seen[resource.id] = number
        result.resources.append(resource)
    result.source = SourceInfo(file=table.file, sha256=table.sha256, dialect=chosen, rows=len(result.resources))
    return result
