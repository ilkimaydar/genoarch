"""Panels and reference sets (SL08 backlog task 13; section 2.2 `PanelVersion`, 4.2 `curated_input`, 4.5 panels, owner decision D-SL08-7).

A panel is an immutable, hashed version of a list of gene symbols (a gene panel, a list of prior hits, or an exclude list). It is lab-authored or imported
from a file
the user uploads: this module reads a text the caller hands over and makes no request to any panel service. An imported panel stays private to the workspace and
cannot be exported until a person records that its terms were read (the default of D-SL08-7, label `DEFAULT_ASSUMED`; the switch is
`ExtSettings.imported_panels_private_until_terms_read`). No terms of any panel service were read: the only source in the tests is a SYNTHETIC fixture file, and
every imported panel is `unverified` as to licence until a person records otherwise (backlog flag LICENCE).

A run that uses a panel as a filter or a prior is stamped `curated_input`, which the dossier layer never labels calibrated (SL08 4.2). Panels never appear in
a share
(SL08 4.1): `panel_leaks` checks a payload for any panel id or panel hash.

The panel file format here is this package's own: one gene symbol per line, `#` comment lines, an optional first line `hgnc_symbol`, and the SYNTHETIC label
line
that the example files carry. The file layout of any real panel service is UNVERIFIED and not read. A symbol is checked for shape only (letters, digits,
hyphen); a
check against the real symbol list needs a pinned list that this package does not hold.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Annotated, Any, Literal, Optional

from genoarch_resources.enums import RESTRICTED_CLASSES, LicenceClass
from genoarch_review import AuditChain, Outcome, Session
from genoarch_review.audit import AuditRejected
from genoarch_schema import canonical_json, sha256_hex
from pydantic import AfterValidator, Field, StringConstraints, model_validator

from ._base import EXAMPLE_HEADER, RUO_NOTICE, Hex64, Id, StrictModel, role_allowed
from .settings import DefaultLabel, ExtSettings
from .text import WORDING

__all__ = [
    "LICENCE_STATUSES",
    "PANEL_KINDS",
    "SOURCE_TYPES",
    "USES",
    "CuratedInputStamp",
    "PanelEntry",
    "PanelFileError",
    "PanelSource",
    "PanelStore",
    "PanelVersion",
    "TermsReadRecord",
    "content_hash",
    "curated_input_stamp",
    "panel_leaks",
    "parse_panel_text",
]

PANEL_KINDS = ("gene_panel", "prior_hits", "exclude_list")  # SL08 2.2
SOURCE_TYPES = ("lab", "imported")  # SL08 2.2
# SL08 2.2 names `licence_status` without a list of values. These three are this package's pick (UNVERIFIED): a lab panel is the lab's own, an imported panel is
# unverified until a person records that its terms were read.
LICENCE_STATUSES = ("lab_authored", "unverified", "terms_read")
USES = ("filter", "prior")  # SL08 4.2: "a run that uses a panel as filter or prior"
SYMBOL_PATTERN = r"^[A-Za-z][A-Za-z0-9-]{0,24}$"  # the shape of a symbol, not a lookup (UNVERIFIED shape; the real guard is a pinned symbol list)
_SYMBOL = re.compile(SYMBOL_PATTERN)


def _utc(value: str) -> str:
    from genoarch_prov import parse_utc_timestamp

    if parse_utc_timestamp(value) is None:
        raise ValueError("expected a real UTC time written YYYY-MM-DDTHH:MM:SS[.f]Z")
    return value


UtcTime = Annotated[str, AfterValidator(_utc)]
Symbol = Annotated[str, StringConstraints(pattern=SYMBOL_PATTERN)]


class PanelFileError(ValueError):
    """A panel file that cannot be read. `code` is closed; `lines` are line numbers only, never the text of a line."""

    def __init__(self, code: str, lines: Sequence[int] = ()) -> None:
        super().__init__(code if not lines else f"{code} (lines {', '.join(str(n) for n in lines[:10])})")
        self.code = code
        self.lines = tuple(lines)


def content_hash(kind: str, symbols: Iterable[str]) -> str:
    """SHA-256 of the canonical form of a panel: its kind and its sorted, de-duplicated symbols. The same content gives the same hash whatever the order."""
    return sha256_hex({"kind": kind, "entries": sorted(set(symbols))})


class PanelEntry(StrictModel):
    """One entry of a panel (SL08 2.2: `{ hgnc_symbol }`)."""

    hgnc_symbol: Symbol


class PanelSource(StrictModel):
    """Where a panel came from (SL08 2.2: `{ type: lab|imported, licence_status }`)."""

    type: Literal["lab", "imported"]
    licence_status: Literal["lab_authored", "unverified", "terms_read"]

    @model_validator(mode="after")
    def _consistent(self) -> "PanelSource":
        if (self.type == "lab") != (self.licence_status == "lab_authored"):
            raise ValueError("a lab panel is lab_authored and an imported one is not")
        return self


class PanelVersion(StrictModel):
    """One immutable version of a panel (SL08 2.2 `PanelVersion`). `content_sha256` is checked against the entries when the record is built."""

    panel_id: Id
    n: Annotated[int, Field(ge=1)]
    kind: Literal["gene_panel", "prior_hits", "exclude_list"]
    entries: tuple[PanelEntry, ...] = Field(min_length=1)
    content_sha256: Hex64
    source: PanelSource
    created_by: Id
    at: UtcTime

    @model_validator(mode="after")
    def _hash_matches(self) -> "PanelVersion":
        symbols = [e.hgnc_symbol for e in self.entries]
        if symbols != sorted(set(symbols)):
            raise ValueError("entries are sorted and unique")
        if self.content_sha256 != content_hash(self.kind, symbols):
            raise ValueError("content_sha256 does not match the entries")
        return self

    def symbols(self) -> tuple[str, ...]:
        """The gene symbols of the panel, sorted."""
        return tuple(e.hgnc_symbol for e in self.entries)


class TermsReadRecord(StrictModel):
    """A person's statement that the terms of an imported panel were read, with the licence class they found. An assertion: the platform cannot check it.
    Each statement is also a `panel.terms_read` audit row (ids and the class, no text)."""

    panel_id: Id
    n: Annotated[int, Field(ge=1)]
    licence_class: str
    recorded_by: Id
    session_id: Id
    at: UtcTime


def parse_panel_text(text: str) -> tuple[tuple[str, ...], int]:
    """Read a panel file: (sorted unique symbols, number of duplicate lines). Refuses with a closed code and line numbers, never the offending text.

    Codes: `PANEL_FILE_NOT_TEXT`, `PANEL_FILE_EMPTY`, `PANEL_FILE_BAD_LINE` (more than one field or a symbol of the wrong shape).
    """
    if not isinstance(text, str):
        raise PanelFileError("PANEL_FILE_NOT_TEXT")
    symbols: list[str] = []
    bad: list[int] = []
    seen_data = False
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#") or (number == 1 and line == EXAMPLE_HEADER):
            continue
        if not seen_data and line.lower() == "hgnc_symbol":
            seen_data = True
            continue
        seen_data = True
        if not _SYMBOL.match(line):
            bad.append(number)
            continue
        symbols.append(line)
    if bad:
        raise PanelFileError("PANEL_FILE_BAD_LINE", bad)
    if not symbols:
        raise PanelFileError("PANEL_FILE_EMPTY")
    unique = sorted(set(symbols))
    return tuple(unique), len(symbols) - len(unique)


@dataclass(frozen=True)
class CuratedInputStamp:
    """The stamp of SL08 4.2: the run used curated panels, so its output is `curated_input` and never labelled calibrated."""

    input_class: str
    used_as: str
    panels: tuple[tuple[str, int, str], ...]
    calibration_label_allowed: bool
    stamp_sha256: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "input_class": self.input_class,
            "used_as": self.used_as,
            "panels": [{"panel_id": p, "n": n, "content_sha256": h} for p, n, h in self.panels],
            "calibration_label_allowed": self.calibration_label_allowed,
            "stamp_sha256": self.stamp_sha256,
            "notice": WORDING["panel.curated_input"].text,
        }


def curated_input_stamp(versions: Sequence[PanelVersion], used_as: str) -> CuratedInputStamp:
    """Stamp a run that uses panels as a filter or a prior. Refuses an empty list and a use other than `filter` or `prior`."""
    if used_as not in USES:
        raise ValueError("a panel is used as a filter or a prior")
    if not versions:
        raise ValueError("a curated_input stamp names at least one panel version")
    panels = tuple(sorted((v.panel_id, v.n, v.content_sha256) for v in versions))
    body = {"input_class": "curated_input", "used_as": used_as, "panels": [list(p) for p in panels]}
    return CuratedInputStamp("curated_input", used_as, panels, False, sha256_hex(body))


def panel_leaks(payload: Any, versions: Iterable[PanelVersion]) -> list[str]:
    """Where a payload (a share view, an export) names a panel by id or by hash. SL08 4.1: notes and panels never appear in a share. Empty means none found.

    Gene symbols are not searched for: a dossier legitimately names genes that a panel also lists.
    """
    text = canonical_json(payload) if not isinstance(payload, str) else payload
    leaks: list[str] = []
    for v in versions:
        if v.panel_id in text:
            leaks.append(f"{v.panel_id}: id")
        if v.content_sha256 in text:
            leaks.append(f"{v.panel_id}: hash")
    return sorted(set(leaks))


class PanelStore:
    """Append-only panel versions for one workspace. `audit` receives a `panel.publish` row (ids and hashes only) before each version is stored, and a
    `panel.terms_read` row (ids and the licence class, no text) for each statement that the terms of an imported panel were read.

    `scope_id` is the id written in the audit row's case field: SL08 2.2 says every table carries `case_id`, but `PanelVersion` has no case field, so the
    workspace
    id stands in (a spec conflict listed in the report).
    """

    def __init__(self, *, audit: AuditChain, scope_id: str, settings: ExtSettings = ExtSettings()) -> None:
        self._audit = audit
        self._scope = scope_id
        self._settings = settings
        self._versions: dict[str, list[PanelVersion]] = {}
        self._terms: dict[tuple[str, int], TermsReadRecord] = {}

    @property
    def labels(self) -> tuple[DefaultLabel, ...]:
        """The `DEFAULT_ASSUMED` label of the choice behind the privacy rule."""
        return self._settings.labels("D-SL08-7")

    def publish(
        self,
        *,
        panel_id: str,
        kind: str,
        source_type: str,
        actor: str,
        role: str,
        at: str,
        symbols: Optional[Iterable[str]] = None,
        text: Optional[str] = None,
    ) -> Outcome:
        """Store a new version. Give `symbols` (a lab panel) or `text` (an uploaded file). The caller supplies the time; the role must be one that may edit
        panels."""
        if not role_allowed("match_import_triage_panels", role):
            return Outcome(False, "ROLE_NOT_ALLOWED", "This role may not edit panels.")
        if (symbols is None) == (text is None):
            return Outcome(False, "BAD_PANEL", "Give either a list of symbols or a file text.")
        if kind not in PANEL_KINDS or source_type not in SOURCE_TYPES:
            return Outcome(False, "BAD_PANEL", "The panel kind or the source type is not one of the allowed values.")
        if (source_type == "imported") != (text is not None):
            return Outcome(False, "BAD_PANEL", "An imported panel comes from a file text and a lab panel from a list.")
        try:
            if text is not None:
                found, _duplicates = parse_panel_text(text)
            else:
                found = tuple(sorted(set(symbols or ())))
                if not found or not all(isinstance(s, str) and _SYMBOL.match(s) for s in found):
                    raise PanelFileError("PANEL_FILE_BAD_LINE")
        except PanelFileError as error:
            return Outcome(False, error.code, "The panel could not be read: " + str(error))
        number = len(self._versions.get(panel_id, ())) + 1
        status = "lab_authored" if source_type == "lab" else "unverified"
        try:
            version = PanelVersion(
                panel_id=panel_id,
                n=number,
                kind=kind,  # type: ignore[arg-type]
                entries=tuple(PanelEntry(hgnc_symbol=s) for s in found),
                content_sha256=content_hash(kind, found),
                source=PanelSource(type=source_type, licence_status=status),  # type: ignore[arg-type]
                created_by=actor,
                at=at,
            )
            self._audit.append(
                "panel.publish",
                actor=actor,
                case_id=self._scope,
                at=at,
                detail={"panel_id": panel_id, "n": number, "kind": kind, "content_sha256": version.content_sha256},
            )
        except (ValueError, AuditRejected):
            return Outcome(False, "BAD_PANEL", "The panel record was refused: an id, a time or a symbol is not in the allowed form.")
        self._versions.setdefault(panel_id, []).append(version)
        return Outcome(True, "OK", "Panel version stored.", record=version)

    def versions(self, panel_id: str) -> tuple[PanelVersion, ...]:
        return tuple(self._versions.get(panel_id, ()))

    def latest(self, panel_id: str) -> Optional[PanelVersion]:
        found = self._versions.get(panel_id)
        return found[-1] if found else None

    def get(self, panel_id: str, n: int) -> Optional[PanelVersion]:
        found = self._versions.get(panel_id, ())
        return found[n - 1] if 1 <= n <= len(found) else None

    def record_terms_read(self, *, panel_id: str, n: int, licence_class: str, actor: str, role: str, session: Session, at: str) -> Outcome:
        """A person says they read the terms of an imported panel and names the licence class they found (a `genoarch_resources` class). Owner only,
        interactive session."""
        version = self.get(panel_id, n)
        if version is None:
            return Outcome(False, "UNKNOWN_PANEL", "No such panel version.")
        if version.source.type != "imported":
            return Outcome(False, "NOT_IMPORTED", "Only an imported panel has terms to read.")
        if role != "owner":
            return Outcome(False, "ROLE_NOT_ALLOWED", "Only the owner can record that the terms were read.")
        if not session.interactive:
            return Outcome(False, "SESSION_NOT_INTERACTIVE", "Recording that the terms were read is a human action; an API key or automation cannot do it.")
        try:
            parsed = LicenceClass.parse(licence_class)
            record = TermsReadRecord(panel_id=panel_id, n=n, licence_class=parsed.value, recorded_by=actor, session_id=session.session_id, at=at)
        except ValueError:
            return Outcome(False, "BAD_LICENCE_CLASS", "The licence class is not one of the register's classes.")
        try:
            self._audit.append(
                "panel.terms_read",
                actor=actor,
                case_id=self._scope,
                at=at,
                detail={"panel_id": panel_id, "n": n, "licence_class": parsed.value},
            )
        except AuditRejected:
            return Outcome(False, "BAD_PANEL", "The statement was refused: an id or a time is not in the allowed form.")
        self._terms[(panel_id, n)] = record
        return Outcome(True, "OK", "Recorded as your statement; the platform cannot check it.", record=record)

    def licence_status(self, panel_id: str, n: int) -> Optional[str]:
        """The licence state of a version as this workspace holds it: `lab_authored`, `unverified`, or `terms_read` once the owner has recorded that the
        terms of an imported panel were read (a statement the platform cannot check). The stored version is immutable and keeps its own value; None if there
        is no such version."""
        version = self.get(panel_id, n)
        if version is None:
            return None
        if version.source.type == "imported" and (panel_id, n) in self._terms:
            return "terms_read"
        return version.source.licence_status

    def release_state(self, panel_id: str, n: int) -> Outcome:
        """Whether a panel version may leave the workspace. `ok` False carries the code: `PANEL_PRIVATE_TERMS_NOT_READ` or `PANEL_LICENCE_RESTRICTED`."""
        version = self.get(panel_id, n)
        if version is None:
            return Outcome(False, "UNKNOWN_PANEL", "No such panel version.")
        if version.source.type == "lab":
            return Outcome(True, "OK", "A lab panel may leave the workspace.", record=version)
        terms = self._terms.get((panel_id, n))
        if terms is not None and LicenceClass.parse(terms.licence_class) in RESTRICTED_CLASSES:
            return Outcome(False, "PANEL_LICENCE_RESTRICTED", "The terms that were read restrict who may receive this panel.")
        if self._settings.imported_panels_private_until_terms_read and terms is None:
            return Outcome(False, "PANEL_PRIVATE_TERMS_NOT_READ", WORDING["panel.private"].text)
        return Outcome(True, "OK", "The panel may leave the workspace.", record=version)

    def export_text(self, panel_id: str, n: int) -> Outcome:
        """The panel as a plain list file (banner, source lines, symbols) when `release_state` allows it. The text is the file the caller offers; nothing is
        sent."""
        allowed_out = self.release_state(panel_id, n)
        if not allowed_out.ok:
            return allowed_out
        version = allowed_out.record
        statement = " (the owner's statement, not checked)" if self.licence_status(panel_id, n) == "terms_read" else ""
        lines = [
            RUO_NOTICE,
            f"# panel {version.panel_id} version {version.n} kind {version.kind} hash {version.content_sha256}",
            f"# source {version.source.type} licence_status {self.licence_status(panel_id, n)}{statement}",
            "hgnc_symbol",
            *version.symbols(),
        ]
        return Outcome(True, "OK", "The panel file was built. Nothing was sent.", record="\n".join(lines) + "\n")
