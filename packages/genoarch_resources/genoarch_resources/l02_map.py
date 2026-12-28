"""Derive the dataset-register fields for rows of L02A and L02B.

The two licence registers record a verdict (OPEN, ATTRIBUTION, SHARE_ALIKE, RESTRICTED, BLOCKER, UNVERIFIED), not the
licence class, cost, commercial-use status and status of ``_BRIEF_datasets.md``. This module maps one onto the other.

* Generic rules (``derive``) cover the verdicts whose meaning is mechanical: OPEN, ATTRIBUTION, SHARE_ALIKE, UNVERIFIED.
* Rows whose verdict is RESTRICTED or BLOCKER need a person's reading of the row's text, so each one has an entry in
  ``data/l02_overrides.tsv`` with a one-line basis. A RESTRICTED or BLOCKER row without an entry gets licence class
  UNKNOWN and is reported as an error: it fails closed, never open.
* Cost is UNKNOWN unless an override states it, because L02A and L02B record terms, not price or sign-up.

These classes are proposals for the owner to confirm (ENG01 section 12 puts the licence seed in review tier 0). They are
information for a software owner, not legal advice.
"""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .enums import CommercialUse, Cost, Kind, LicenceClass, Status
from .errors import ValidationIssue
from .tsv import read_tsv

VERDICTS = ("OPEN", "ATTRIBUTION", "SHARE_ALIKE", "RESTRICTED", "BLOCKER", "UNVERIFIED")
OVERRIDES_FILE = Path(__file__).parent / "data" / "l02_overrides.tsv"

_CC0 = re.compile(r"\bCC0\b|public domain", re.IGNORECASE)
_CC_BY_LEADS = re.compile(r"^\s*(?:CC[ -]BY|Creative Commons Attribution)(?![ -]?(?:SA|NC|ND|Non|Share))", re.IGNORECASE)

# L02A's commercial_use column is an enumeration; "YES: provisional" is still a YES (the row's status is CANDIDATE then).
_L02A_COMMERCIAL: Dict[str, CommercialUse] = {
    "YES": CommercialUse.YES,
    "YES: PROVISIONAL": CommercialUse.YES,
    "NO": CommercialUse.NO,
    "CONDITIONAL": CommercialUse.NEEDS_LICENCE,
    "NOT_STATED": CommercialUse.UNKNOWN,
    "UNKNOWN": CommercialUse.UNKNOWN,
}


@dataclass(frozen=True)
class Override:
    """A person's reading of one row. Empty fields mean: use the generic rule."""

    resource_id: str
    verdict_when_written: str
    licence_class: Optional[LicenceClass]
    commercial_use: Optional[CommercialUse]
    kind: Optional[Kind]
    status: Optional[Status]
    cost: Optional[Cost]
    basis: str


@dataclass(frozen=True)
class Derived:
    """Fields derived for one L02 row."""

    licence_class: LicenceClass
    commercial_use: CommercialUse
    status: Status
    kind: Kind
    cost: Cost


def load_overrides(path: Optional[Path] = None) -> Tuple[Dict[str, Override], List[ValidationIssue]]:
    """Load the overrides file (default: the one packaged with this module) with row-level validation."""
    path = path or OVERRIDES_FILE
    table, issues = read_tsv(path)
    result: Dict[str, Override] = {}
    if table is None:
        return result, issues
    required = ("resource_id", "verdict_when_written", "basis")
    index = {name: i for i, name in enumerate(table.columns)}
    for column in required:
        if column not in index:
            issues.append(ValidationIssue(table.file, 1, column, "required column is missing"))
    if any(c not in index for c in required):
        return result, issues
    optional = {"licence_class": LicenceClass, "commercial_use": CommercialUse, "kind": Kind, "status": Status, "cost": Cost}

    for number, cells in table.rows:
        rid = cells[index["resource_id"]]
        verdict = cells[index["verdict_when_written"]].upper()
        basis = cells[index["basis"]]
        if not rid:
            issues.append(ValidationIssue(table.file, number, "resource_id", "must not be empty"))
            continue
        if rid in result:
            issues.append(ValidationIssue(table.file, number, "resource_id", f"{rid} appears twice"))
            continue
        if verdict not in VERDICTS:
            issues.append(ValidationIssue(table.file, number, "verdict_when_written", f"{verdict!r} is not one of {', '.join(VERDICTS)}"))
            continue
        if not basis:
            issues.append(ValidationIssue(table.file, number, "basis", "every override needs a one-line basis in your own words"))
            continue
        parsed: Dict[str, object] = {}
        bad = False
        for column, enum_cls in optional.items():
            raw = cells[index[column]] if column in index else ""
            if not raw:
                parsed[column] = None
                continue
            try:
                parsed[column] = enum_cls.parse(raw)
            except ValueError as exc:
                issues.append(ValidationIssue(table.file, number, column, str(exc)))
                bad = True
        if bad:
            continue
        result[rid] = Override(
            resource_id=rid,
            verdict_when_written=verdict,
            licence_class=parsed["licence_class"],  # type: ignore[arg-type]
            commercial_use=parsed["commercial_use"],  # type: ignore[arg-type]
            kind=parsed["kind"],  # type: ignore[arg-type]
            status=parsed["status"],  # type: ignore[arg-type]
            cost=parsed["cost"],  # type: ignore[arg-type]
            basis=basis,
        )
    return result, issues


def _generic_class(verdict: str, licence_text: str) -> Optional[LicenceClass]:
    """Class for the mechanical verdicts; None for RESTRICTED and BLOCKER, which need an override."""
    if verdict == "UNVERIFIED":
        return LicenceClass.UNKNOWN
    if verdict == "SHARE_ALIKE":
        return LicenceClass.OPEN_SHAREALIKE
    if verdict == "OPEN":
        if _CC0.search(licence_text):
            return LicenceClass.OPEN_CC0
        if _CC_BY_LEADS.match(licence_text):
            return LicenceClass.OPEN_CC_BY
        return LicenceClass.OPEN_ATTRIBUTION_OTHER
    if verdict == "ATTRIBUTION":
        return LicenceClass.OPEN_CC_BY if _CC_BY_LEADS.match(licence_text) else LicenceClass.OPEN_ATTRIBUTION_OTHER
    return None


def derive(
    *,
    dialect: str,
    file: str,
    row: int,
    rid: str,
    verdict: str,
    grade: Optional[str],
    licence_text: str,
    commercial_raw: str,
    hosted: str,
    override: Optional[Override],
    issues: List[ValidationIssue],
) -> Derived:
    """Derive class, commercial use, status, kind and cost for one L02A (``l02a``) or L02B (``l02b``) row.

    Problems are appended to ``issues`` (with the column name) and the most restrictive value is used, so a bad row never
    comes out looking cleared.
    """
    if verdict not in VERDICTS:
        issues.append(ValidationIssue(file, row, "verdict", f"{verdict!r} is not one of {', '.join(VERDICTS)}"))
        verdict = "UNVERIFIED"
    if override is not None and override.verdict_when_written != verdict:
        issues.append(
            ValidationIssue(
                file,
                row,
                "verdict",
                f"override for {rid} was written for verdict {override.verdict_when_written} but the file says {verdict}; "
                "re-read the row and update the override",
            )
        )
        override = None

    needs_override = verdict in ("RESTRICTED", "BLOCKER")

    # licence class
    if override is not None and override.licence_class is not None:
        licence_class = override.licence_class
    else:
        generic = _generic_class(verdict, licence_text)
        if generic is None:
            issues.append(ValidationIssue(file, row, "verdict", f"{rid} is {verdict} and has no entry in l02_overrides.tsv; licence class set to UNKNOWN"))
            licence_class = LicenceClass.UNKNOWN
        else:
            licence_class = generic

    # commercial use
    if override is not None and override.commercial_use is not None:
        commercial = override.commercial_use
    elif dialect == "l02a":
        key = commercial_raw.strip().upper()
        if key in _L02A_COMMERCIAL:
            commercial = _L02A_COMMERCIAL[key]
        else:
            issues.append(
                ValidationIssue(file, row, "commercial_use", f"{commercial_raw!r} is not one of {', '.join(sorted(_L02A_COMMERCIAL))}; set to UNKNOWN")
            )
            commercial = CommercialUse.UNKNOWN
    else:  # l02b: free text, so the verdict decides (OPEN and ATTRIBUTION are judged permissive for a hosted, charging service)
        if verdict in ("OPEN", "ATTRIBUTION"):
            commercial = CommercialUse.YES
        else:
            commercial = CommercialUse.UNKNOWN
            if verdict in ("SHARE_ALIKE", "RESTRICTED", "BLOCKER"):
                issues.append(
                    ValidationIssue(file, row, "commercial_use", f"{rid} is {verdict} and has no commercial_use in l02_overrides.tsv; set to UNKNOWN")
                )

    # status
    if override is not None and override.status is not None:
        status = override.status
    elif verdict == "UNVERIFIED" or grade in ("B", "C"):
        status = Status.CANDIDATE
    elif needs_override:
        status = Status.RESTRICTED_OWNER_ACTION
    else:
        status = Status.VERIFIED_OPEN

    # kind
    if override is not None and override.kind is not None:
        kind = override.kind
    elif dialect == "l02a":
        kind = Kind.DATA
    else:
        kind = Kind.SERVICE if hosted.strip().lower().startswith("hosted") else Kind.MODEL

    cost = override.cost if override is not None and override.cost is not None else Cost.UNKNOWN
    return Derived(licence_class=licence_class, commercial_use=commercial, status=status, kind=kind, cost=cost)
