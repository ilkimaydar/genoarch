"""Orphadata release ingest (task B2, spec sections 3, 4.2, 6 and 7): parse one release, test its format, pin it, diff two releases, fall back on drift.

The licence reading is open (LICENCE flag of B2: the AI-use statement is unread), so this module only reads bytes handed to it. Its tests read SYNTHETIC files.

UNVERIFIED: the element names of the real Orphadata epidemiology XML and the "new format" of December 2026 (spec section 3 says the format is not described).
The names below are a stand-in held in one `FormatContract`; the real release spreads epidemiology, names and gene associations over several files (spec
section 3), and the stand-in puts them into one file so that one parser and one contract test can be shown. When the real names are read, only the contract
changes. The vocabulary of types and classes is the one of `genoarch_landscape.vocab` (spec 4.2); a value outside it is a format error, not a guess.

Safety: a file with a DOCTYPE or an ENTITY declaration is refused before parsing (no entity expansion), and a file above `MAX_XML_BYTES` is refused.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import date
from typing import Any, Optional, Sequence

from genoarch_landscape.matching import normalise_text
from genoarch_landscape.models import DiseaseRef
from genoarch_landscape.sources import SourceError
from genoarch_landscape.vocab import EPI_CLASSES, EPI_TYPES

from .files import Choice, newest_valid

MAX_XML_BYTES = 64 * 1024 * 1024  # a named limit (my pick): about 2.5 times the 25.96 MB that spec section 3 reports for the December 2026 file
_RELEASED = re.compile(r"^[0-9]{4}-(0[1-9]|1[0-2])$")
_NUMBER = re.compile(r"^[0-9]+(\.[0-9]+)?$")


class FormatError(ValueError):
    """The file does not fit the contract. `code` is a closed word; the message never repeats the offending text (it is third-party data)."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class FormatContract:
    """Element and attribute names the parser needs. UNVERIFIED against the real files (see the module text)."""

    contract_id: str = "SYNTHETIC-ORPHADATA-STAND-IN-V1"
    root: str = "OrphadataRelease"
    release: str = "Release"
    version_attr: str = "version"
    released_attr: str = "released"
    disorder_list: str = "DisorderList"
    disorder: str = "Disorder"
    orpha_id: str = "OrphaId"
    name: str = "Name"
    synonym_list: str = "SynonymList"
    synonym: str = "Synonym"
    gene_association: str = "GeneAssociation"
    prevalence_list: str = "PrevalenceList"
    prevalence: str = "Prevalence"
    prevalence_type: str = "PrevalenceType"
    prevalence_class: str = "PrevalenceClass"
    geography: str = "PrevalenceGeographic"
    validation: str = "ValidationStatus"
    validated_value: str = "Validated"
    average: str = "AveragePer100k"


@dataclass(frozen=True)
class EpiRow:
    """One prevalence row exactly as the engine reads it (spec 4.2: all rows are kept, typed)."""

    type: str
    cls: str
    geography: str
    validated: bool
    avg_per_100k: Optional[float]

    def to_plain(self) -> dict[str, Any]:
        return {"type": self.type, "class": self.cls, "geography": self.geography, "avg_per_100k": self.avg_per_100k, "validated": self.validated}


@dataclass(frozen=True)
class Disorder:
    orpha_id: str
    name: str
    synonyms: tuple[str, ...]
    gene_association: Optional[bool]  # None: the file does not say (unknown, which lowers the stratum floor in the engine)
    epidemiology: tuple[EpiRow, ...]


@dataclass(frozen=True)
class OrphadataRelease:
    version: str
    released: str  # YYYY-MM
    disorders: tuple[Disorder, ...]

    def released_on(self) -> date:
        """The first day of the release month (the release day is not in the file; the pin is month-resolution, spec 6)."""
        return date(int(self.released[:4]), int(self.released[5:7]), 1)

    def to_replay(self) -> dict[str, Any]:
        """The entry of `orphadata_releases` that `ReplaySources` and the engine read."""
        return {
            "version": self.version,
            "released": self.released,
            "epidemiology": {d.orpha_id: [row.to_plain() for row in d.epidemiology] for d in self.disorders if d.epidemiology},
            "gene_association": {d.orpha_id: d.gene_association for d in self.disorders if d.gene_association is not None},
        }

    def synonym_table(self) -> dict[str, tuple[str, ...]]:
        """Normalised name or synonym text to the identifiers that carry it: the exact-synonym table of the designation mapper (spec 4.4)."""
        table: dict[str, list[str]] = {}
        for d in self.disorders:
            for text in (d.name, *d.synonyms):
                ids = table.setdefault(normalise_text(text), [])
                if d.orpha_id not in ids:
                    ids.append(d.orpha_id)
        return {text: tuple(ids) for text, ids in sorted(table.items())}


def normalise_orpha_id(text: str) -> str:
    """`ORPHA:<digits>` for a plain number, the id itself when it already has a closed form (ORPHA, MONDO or SYNTH); anything else is a format error."""
    value = text.strip()
    if value.isdigit():
        value = f"ORPHA:{int(value)}"
    try:
        return DiseaseRef.model_validate({"id": value}).id
    except ValueError:
        raise FormatError("bad_identifier") from None


def _load(body: bytes) -> ET.Element:
    if len(body) > MAX_XML_BYTES:
        raise FormatError("too_large")
    head = body[:1_048_576].upper()
    if b"<!DOCTYPE" in head or b"<!ENTITY" in head:
        raise FormatError("doctype_refused")
    try:
        return ET.fromstring(body)
    except ET.ParseError:
        raise FormatError("not_well_formed") from None


def _text(parent: ET.Element, tag: str) -> Optional[str]:
    child = parent.find(tag)
    if child is None or child.text is None:
        return None
    return child.text.strip() or None


def _require(parent: ET.Element, tag: str) -> str:
    value = _text(parent, tag)
    if value is None:
        raise FormatError(f"missing_element:{tag}")
    return value


def _prevalence(node: ET.Element, c: FormatContract) -> EpiRow:
    ptype, pclass = _require(node, c.prevalence_type), _require(node, c.prevalence_class)
    if ptype not in EPI_TYPES:
        raise FormatError("unknown_value:type")
    if pclass not in EPI_CLASSES:
        raise FormatError("unknown_value:class")
    average = _text(node, c.average)
    if average is not None and not _NUMBER.match(average):
        raise FormatError("bad_number")
    return EpiRow(ptype, pclass, _require(node, c.geography), _text(node, c.validation) == c.validated_value, float(average) if average is not None else None)


def parse_release(body: bytes, contract: FormatContract = FormatContract()) -> OrphadataRelease:
    """Parse one release. Raises `FormatError` with a closed code; nothing is guessed, defaulted or dropped silently."""
    root = _load(body)
    if root.tag != contract.root:
        raise FormatError("wrong_root")
    release = root.find(contract.release)
    if release is None:
        raise FormatError(f"missing_element:{contract.release}")
    version, released = release.get(contract.version_attr), release.get(contract.released_attr)
    if not version or not version.strip():
        raise FormatError("missing_version")
    if not released or not _RELEASED.match(released):
        raise FormatError("bad_release_month")
    listing = root.find(contract.disorder_list)
    if listing is None:
        raise FormatError(f"missing_element:{contract.disorder_list}")
    disorders: list[Disorder] = []
    seen: set[str] = set()
    for node in listing.findall(contract.disorder):
        oid = normalise_orpha_id(_require(node, contract.orpha_id))
        if oid in seen:
            raise FormatError("duplicate_id")
        seen.add(oid)
        flag = _text(node, contract.gene_association)
        if flag not in (None, "true", "false"):
            raise FormatError("bad_flag")
        synonyms = tuple(s.text.strip() for s in node.findall(f"{contract.synonym_list}/{contract.synonym}") if s.text and s.text.strip())
        rows = tuple(_prevalence(p, contract) for p in node.findall(f"{contract.prevalence_list}/{contract.prevalence}"))
        disorders.append(Disorder(oid, _require(node, contract.name), synonyms, None if flag is None else flag == "true", rows))
    if not disorders:
        raise FormatError("no_disorders")
    return OrphadataRelease(version.strip(), released, tuple(disorders))


@dataclass(frozen=True)
class ContractReport:
    """The format contract test (spec section 7): whether a file parses, and what it holds."""

    ok: bool
    issue: Optional[str]
    n_disorders: int
    version: Optional[str]
    released: Optional[str]


def check_contract(body: bytes, contract: FormatContract = FormatContract()) -> ContractReport:
    """Run the contract test over one file. A drifted file gives `ok=False` and one closed issue code."""
    try:
        release = parse_release(body, contract)
    except FormatError as err:
        return ContractReport(False, err.code, 0, None, None)
    return ContractReport(True, None, len(release.disorders), release.version, release.released)


@dataclass(frozen=True)
class ReleaseDiff:
    """The diff watch: what changed between two releases (spec section 3 names a diff watch). Counts and sorted ids only; no threshold is invented."""

    added: tuple[str, ...]
    removed: tuple[str, ...]
    epidemiology_changed: tuple[str, ...]
    gene_association_changed: tuple[str, ...]

    @property
    def empty(self) -> bool:
        return not (self.added or self.removed or self.epidemiology_changed or self.gene_association_changed)

    def to_plain(self) -> dict[str, Any]:
        return {
            "added": list(self.added),
            "removed": list(self.removed),
            "epidemiology_changed": list(self.epidemiology_changed),
            "gene_association_changed": list(self.gene_association_changed),
        }


def diff_releases(old: OrphadataRelease, new: OrphadataRelease) -> ReleaseDiff:
    """Identifier-level differences from `old` to `new`; a row is compared as a set of (type, geography, class, validated) values."""
    before, after = {d.orpha_id: d for d in old.disorders}, {d.orpha_id: d for d in new.disorders}

    def rows(d: Disorder) -> frozenset[tuple[str, str, str, bool]]:
        return frozenset((r.type, r.geography, r.cls, r.validated) for r in d.epidemiology)

    shared = sorted(set(before) & set(after))
    return ReleaseDiff(
        tuple(sorted(set(after) - set(before))),
        tuple(sorted(set(before) - set(after))),
        tuple(i for i in shared if rows(before[i]) != rows(after[i])),
        tuple(i for i in shared if before[i].gene_association != after[i].gene_association),
    )


def release_pin(release: OrphadataRelease, retrieved_utc: str, asof_support: str = "approximate") -> dict[str, Any]:
    """The `resources` entry for the release (spec sections 3 and 6): licence class B, pinned release, month resolution.

    `asof_support` is "approximate" because spec section 6 says row dates are not seen; the spec's example file says "exact" (a conflict listed in the README).
    """
    return {
        "version": release.version,
        "released": release.released,
        "licence_class": "B",
        "asof_support": asof_support,
        "endpoint": "local index built from the release files",
        "retrieved_utc": retrieved_utc,
    }


def select_release(files: Sequence[tuple[str, bytes]], today: date, contract: FormatContract = FormatContract()) -> Choice[OrphadataRelease]:
    """The newest file that passes the contract, with its age on `today`.

    Each file comes with the release month (`YYYY-MM`) that the supplier lists for it, so a drifted newest file still counts as the newest: the older release is
    used and `fell_back` says so, with its age shown (spec section 7). A file whose own release month differs from the listed one is treated as drifted. Raises
    `SourceError("NOT_ASSESSED_ERROR")` when no file passes (spec section 7: else NOT_ASSESSED_ERROR), so the stratum gets a floor and nothing is invented.
    """
    entries: list[tuple[str, Optional[OrphadataRelease]]] = []
    for listed, body in files:
        if not _RELEASED.match(listed):
            raise ValueError("the listed release month must look like 2026-12")
        try:
            release: Optional[OrphadataRelease] = parse_release(body, contract)
        except FormatError:
            release = None
        entries.append((listed, release if release is not None and release.released == listed else None))
    choice = newest_valid(entries, lambda e: e[1] is not None, lambda e: date(int(e[0][:4]), int(e[0][5:7]), 1), today)
    if choice is None or choice.item[1] is None:
        raise SourceError("NOT_ASSESSED_ERROR", "no Orphadata release passes the format contract")
    return Choice(choice.item[1], choice.position, choice.fell_back, choice.age_days)
