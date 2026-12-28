"""PII guard: refuses input, dossier or rendered text that looks like an email address, phone number, date of birth or government identifier.

The guard names the class and the place and never repeats the matched value. It cannot find personal names, addresses or free-text clinical
narrative; that limit is stated in the README. Dates in ISO form, hashes, ontology ids and variant keys are not flagged.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Iterator

from .errors import PiiRefusal
from .model import Dossier, iter_text, safe_segment

PII_KEYS = frozenset(
    {
        "email",
        "e_mail",
        "email_address",
        "phone",
        "telephone",
        "mobile",
        "phone_number",
        "ssn",
        "social_security_number",
        "dob",
        "date_of_birth",
        "birth_date",
        "birthdate",
        "birthday",
        "passport",
        "passport_number",
        "national_id",
        "nhs_number",
        "mrn",
        "medical_record_number",
        "patient_name",
        "first_name",
        "last_name",
        "surname",
        "full_name",
        "address",
        "street_address",
        "postcode",
        "zip_code",
    }
)
_DATE_PART = r"(?:\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}|\d{1,2}\s+[a-z]{3,9}\.?,?\s+\d{2,4}|[a-z]{3,9}\.?\s+\d{1,2},?\s+\d{2,4})"
PATTERNS: tuple[tuple[str, "re.Pattern[str]"], ...] = (
    ("email address", re.compile(r"[A-Za-z0-9._%+'-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")),
    ("phone number", re.compile(r"(?<![\w+])\+\d{1,3}[\s.-]?(?:\(\d{1,4}\)[\s.-]?)?\d{2,4}(?:[\s.-]?\d{2,4}){1,3}(?!\w)")),
    ("phone number", re.compile(r"(?<![\w.-])\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}(?![\w-])")),
    ("phone number", re.compile(r"(?<![\w.-])0\d{2,4}[\s-]\d{3,4}[\s-]?\d{3,4}(?![\w-])")),
    ("date of birth", re.compile(r"\b(?:date of birth|d\.?o\.?b\.?|birth ?date|birthday|born(?: on)?)\b[\s:=-]{0,6}" + _DATE_PART, re.IGNORECASE)),
    ("government identifier", re.compile(r"(?<![\w-])\d{3}-\d{2}-\d{4}(?![\w-])")),
    ("government identifier", re.compile(r"\b[A-CEGHJ-PR-TW-Z][A-CEGHJ-NPR-TW-Z]\s?\d{2}\s?\d{2}\s?\d{2}\s?[A-D]\b")),
    (
        "government identifier",
        re.compile(
            r"\b(?:passport|national id|identity (?:card|number)|id card|ssn|social security|tax "
            r"id|taxpayer|driver'?s? licen[cs]e|nhs number|insurance (?:id|number)|health card)\b"
            r"(?:\s+(?:number|no\.?|id|num))?[\s:#=-]{0,4}(?:\d{3}[ -]\d{3}[ -]\d{4}|(?=[A-Za-z0-9-]*\d)[A-Za-z0-9-]{4,})",
            re.IGNORECASE,
        ),
    ),
    (
        "record number",
        re.compile(
            r"\b(?:mrn|medical record(?: number)?|record number|patient id)\b(?:\s+(?:number|no\.?|id|num))?[\s:#=-]{0,4}(?=[A-Za-z0-9-]*\d)[A-Za-z0-9-]{3,}",
            re.IGNORECASE,
        ),
    ),
    ("long identifier number", re.compile(r"(?<![A-Za-z0-9])\d{10,}(?![A-Za-z0-9])")),
)


@dataclass(frozen=True)
class Finding:
    """A suspected personal-data field: where it is and its class (never the value)."""

    pointer: str
    kind: str


def classify_text(text: str) -> list[str]:
    """Return the sorted PII classes a text matches (empty when it looks clean)."""
    return sorted({kind for kind, pattern in PATTERNS if pattern.search(text)})


def is_pii_key(key: str) -> bool:
    """True when a field name is one the guard never accepts, such as dob or email."""
    return key.strip().lower().replace("-", "_").replace(" ", "_") in PII_KEYS


def scan_json(value: Any, pointer: str = "") -> Iterator[Finding]:
    """Yield a finding for every key and string of a parsed JSON value that looks like personal data."""
    if isinstance(value, dict):
        for key, item in value.items():
            here = f"{pointer}/{safe_segment(key)}"
            if is_pii_key(key):
                yield Finding(here, "personal data field name")
            for kind in classify_text(key):
                yield Finding(here, f"{kind} in a field name")
            yield from scan_json(item, here)
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from scan_json(item, f"{pointer}/{index}")
    elif isinstance(value, str):
        for kind in classify_text(value):
            yield Finding(pointer, kind)


def refuse(finding: Finding) -> PiiRefusal:
    """Build the refusal for a finding; the message names the place and the class only."""
    return PiiRefusal(
        "PII-" + finding.kind.upper().replace(" ", "_"), finding.pointer, f"the text looks like a {finding.kind}; remove it before the dossier is built"
    )


def check_input(raw: Any) -> None:
    """Raise PiiRefusal for the first suspected personal-data field of a parsed input."""
    for finding in scan_json(raw):
        raise refuse(finding)


def check_dossier(dossier: Dossier) -> None:
    """Raise PiiRefusal for the first text field of the dossier that looks like personal data."""
    for item in iter_text(dossier):
        for kind in classify_text(item.text):
            raise refuse(Finding(item.pointer, kind))


def check_rendered(text: str, label: str) -> None:
    """Raise PiiRefusal when a rendered document matches a PII pattern; `label` names the output (for example "output:html")."""
    for kind in classify_text(text):
        raise refuse(Finding(label, kind))
