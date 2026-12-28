"""Readers for the family block of S16 section 2 (task S16-02): PLINK PED text, a GA4GH Phenopacket v2 Family block, and CaseSpec v2 members.

All three give the same internal `Pedigree` (test T7 of the spec: both formats, one pedigree). A parser keeps the ids it is given (they are pseudonymous
already, S16 section 2), folds a value it does not know to "unknown" and counts the fold, and refuses a block that carries an identifier-like field
(names, birth dates and free text have no slot, G03-063). PED rules come from S16 section 3 (six fields, parent 0 absent, phenotype 1 control and 2 case,
-9, 0 or text missing); the Family rules from the Phenopacket schema page that section cites (`consanguinous_parents` keeps the schema's own spelling).
Nothing here reads a file or the network.
"""
from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import replace
from typing import Any, Optional

from genoarch_interop import PED_CODES  # the platform's PED refusal vocabulary (codes and messages), reused rather than re-worded

from .model import (
    DEFAULT_CLASS,
    Check,
    ParsedFamily,
    Pedigree,
    PedigreeParseError,
    Person,
    S16InputError,
)
from .validate import echo_safe

PED_PARSE_CODES: dict[str, str] = {code: PED_CODES[code][0] for code in ("E_PED_EMPTY", "E_PED_COLUMNS", "E_PED_MULTIPLE_FAMILIES", "E_PED_INPUT_TYPE")}
FAMILY_PARSE_CODES: dict[str, str] = {
    "E_FAMILY_INPUT_TYPE": "the family block must be a mapping with a pedigree",
    "E_FAMILY_NO_PERSONS": "the family block has no pedigree.persons list",
    "E_FAMILY_PERSON": "a pedigree person is not a mapping or lacks an individual id",
    "E_FAMILY_IDENTIFIER_FIELD": "a pedigree person has a field that could hold a name, a date or free text; those have no slot",
}

_PED_SEX = {"1": "M", "2": "F"}
_PED_STATUS = {"2": "A", "1": "N"}
_PED_SEX_KNOWN = {"0", "1", "2"}
_PED_STATUS_KNOWN = {"0", "1", "2", "-9"}
_FAMILY_SEX = {"MALE": "M", "FEMALE": "F"}
_FAMILY_SEX_KNOWN = {"MALE", "FEMALE", "UNKNOWN_SEX", "OTHER_SEX"}
_FAMILY_STATUS = {"AFFECTED": "A", "UNAFFECTED": "N"}
_FAMILY_STATUS_KNOWN = {"AFFECTED", "UNAFFECTED", "MISSING"}
_PERSON_KEYS = {"family_id", "individual_id", "paternal_id", "maternal_id", "sex", "affected_status"}
_IDENTIFIER_STEMS = ("name", "birth", "dob", "date", "email", "phone", "address", "mrn", "note", "comment", "text")
_CASESPEC_SEX = {"M": "M", "F": "F"}
_CASESPEC_STATUS = {"affected": "A", "unaffected": "N"}
_EXT_KEYS = {"age_band", "mz_twin_of", "liability_class"}


def _snake(key: str) -> str:
    """`individualId` and `individual_id` are the same key (the Phenopacket JSON form is lowerCamelCase)."""
    return re.sub(r"(?<!^)(?=[A-Z])", "_", key).lower()


def _norm(value: Any) -> Optional[str]:
    """A PED or Family parent value: "0", empty and None mean absent."""
    if value is None:
        return None
    text = str(value).strip()
    return None if text in ("", "0") else text


def parse_ped(text: str) -> ParsedFamily:
    """Read PLINK PED or .fam text (FID IID PAT MAT SEX PHENO) for one family. Raises `PedigreeParseError` for an unreadable file."""
    if not isinstance(text, str):
        raise PedigreeParseError("E_PED_INPUT_TYPE")
    rows: list[list[str]] = []
    folded: dict[str, int] = {}
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if not rows and parts[0].lower() in ("fid", "#fid"):
            folded["header_rows"] = folded.get("header_rows", 0) + 1
            continue
        if len(parts) < 6:
            raise PedigreeParseError("E_PED_COLUMNS", f"line {number}")
        if len(parts) > 6:
            folded["rows_with_extra_columns_dropped"] = folded.get("rows_with_extra_columns_dropped", 0) + 1
        rows.append(parts[:6])
    if not rows:
        raise PedigreeParseError("E_PED_EMPTY")
    if len({r[0] for r in rows}) > 1:
        raise PedigreeParseError("E_PED_MULTIPLE_FAMILIES")
    persons = []
    for _, iid, pat, mat, sex, pheno in rows:
        if sex not in _PED_SEX_KNOWN:
            folded["SEX_FOLDED_TO_UNKNOWN"] = folded.get("SEX_FOLDED_TO_UNKNOWN", 0) + 1
        if pheno not in _PED_STATUS_KNOWN:
            folded["AFFECTED_FOLDED_TO_UNKNOWN"] = folded.get("AFFECTED_FOLDED_TO_UNKNOWN", 0) + 1
        persons.append(Person(id=iid, father=_norm(pat), mother=_norm(mat), sex=_PED_SEX.get(sex, "U"), status=_PED_STATUS.get(pheno, "?")))
    return ParsedFamily(Pedigree(rows[0][0], tuple(persons)), folded=dict(sorted(folded.items())))


def parse_family(family: Mapping[str, Any]) -> ParsedFamily:
    """Read a GA4GH Phenopacket v2 Family block (snake_case or lowerCamelCase keys). Reads `pedigree.persons`, the proband subject id and the
    consanguinity flag; every other top-level key is dropped and its name (never its value) is listed. Raises `PedigreeParseError`."""
    if not isinstance(family, Mapping):
        raise PedigreeParseError("E_FAMILY_INPUT_TYPE")
    top = {_snake(str(k)): v for k, v in family.items()}
    ped_block = top.get("pedigree")
    persons_raw = ped_block.get("persons") if isinstance(ped_block, Mapping) else None
    if not isinstance(persons_raw, list) or not persons_raw:
        raise PedigreeParseError("E_FAMILY_NO_PERSONS")
    folded: dict[str, int] = {}
    persons = []
    first_family = None
    for index, record in enumerate(persons_raw):
        if not isinstance(record, Mapping):
            raise PedigreeParseError("E_FAMILY_PERSON", f"pedigree.persons[{index}]")
        rec = {_snake(str(k)): v for k, v in record.items()}
        for key in rec:
            if key not in _PERSON_KEYS and any(stem in key.replace("_", "") for stem in _IDENTIFIER_STEMS):
                raise PedigreeParseError("E_FAMILY_IDENTIFIER_FIELD", f"pedigree.persons[{index}]")
        iid = rec.get("individual_id")
        if iid is None or str(iid).strip() == "":
            raise PedigreeParseError("E_FAMILY_PERSON", f"pedigree.persons[{index}]")
        first_family = first_family or rec.get("family_id")
        sex, status = str(rec.get("sex", "UNKNOWN_SEX")), str(rec.get("affected_status", "MISSING"))
        if sex not in _FAMILY_SEX_KNOWN:
            folded["SEX_FOLDED_TO_UNKNOWN"] = folded.get("SEX_FOLDED_TO_UNKNOWN", 0) + 1
        if status not in _FAMILY_STATUS_KNOWN:
            folded["AFFECTED_FOLDED_TO_UNKNOWN"] = folded.get("AFFECTED_FOLDED_TO_UNKNOWN", 0) + 1
        extra = sorted(set(rec) - _PERSON_KEYS)
        if extra:
            folded["person_fields_dropped"] = folded.get("person_fields_dropped", 0) + len(extra)
        persons.append(Person(
            id=str(iid), father=_norm(rec.get("paternal_id")), mother=_norm(rec.get("maternal_id")),
            sex=_FAMILY_SEX.get(sex, "U"), status=_FAMILY_STATUS.get(status, "?"),
        ))
    proband = top.get("proband")
    subject = proband.get("subject") if isinstance(proband, Mapping) else None
    proband_id = subject.get("id") if isinstance(subject, Mapping) else None
    declared = None
    for key in ("consanguinous_parents", "consanguineous_parents"):  # the schema's own spelling first; the correct spelling is accepted too
        if isinstance(top.get(key), bool):
            declared = top[key]
            break
    family_id = str(top.get("id") or first_family or "FAMILY")
    dropped = tuple(sorted(k for k in top if k not in ("id", "proband", "pedigree", "consanguinous_parents", "consanguineous_parents")))
    pedigree = Pedigree(family_id, tuple(persons), proband=str(proband_id) if proband_id is not None else None, declared_consanguinity=declared)
    return ParsedFamily(pedigree, folded=dict(sorted(folded.items())), dropped_paths=dropped)


def members_to_pedigree(members: Iterable[Any], *, family_id: str = "CASESPEC", proband: str = "P") -> ParsedFamily:
    """Read CaseSpec v2 `pedigree` members (SF4 `Member`: id, father, mother, sex F, M or unknown, affected affected, unaffected or unknown).
    Members may be `genoarch_schema.Member` objects or plain mappings. The CaseSpec proband id is `P`."""
    persons = []
    for member in members:
        get = member.get if isinstance(member, Mapping) else (lambda key, default=None, _m=member: getattr(_m, key, default))
        persons.append(Person(
            id=str(get("id")), father=get("father"), mother=get("mother"),
            sex=_CASESPEC_SEX.get(get("sex", "unknown"), "U"), status=_CASESPEC_STATUS.get(get("affected", "unknown"), "?"),
        ))
    if not persons:
        raise PedigreeParseError("E_FAMILY_NO_PERSONS")
    return ParsedFamily(Pedigree(family_id, tuple(persons), proband=proband))


def read_family(family: Mapping[str, Any]) -> ParsedFamily:
    """Read the `family` block of an S16 request: `{format: "ped" | "phenopacket-family", body}` (S16 section 2)."""
    if not isinstance(family, Mapping) or "format" not in family or "body" not in family:
        raise S16InputError("E_NO_FAMILY", "family")
    fmt = family["format"]
    if fmt == "ped":
        return parse_ped(family["body"])
    if fmt == "phenopacket-family":
        return parse_family(family["body"])
    raise S16InputError("E_FAMILY_FORMAT", "family.format")


def apply_ext(pedigree: Pedigree, ext: Optional[Mapping[str, Any]]) -> tuple[Pedigree, list[Check]]:
    """Apply `ext` (S16 section 2: `{id: {age_band?, mz_twin_of?, liability_class?}}`, by id, no names, no dates).

    The liability class of a person is `liability_class`, else `age_band`, else the default class (my reading of "liability class (age band ...)" in
    section 4.2; UNVERIFIED). An id in `ext` that is not in the pedigree is skipped and reported as a warning."""
    if ext is None:
        return pedigree, []
    if not isinstance(ext, Mapping):
        raise S16InputError("E_EXT_TYPE", "ext")
    by = pedigree.by_id()
    updates: dict[str, dict[str, Any]] = {}
    unknown: list[str] = []
    for pid, entry in ext.items():
        if not isinstance(entry, Mapping) or set(entry) - _EXT_KEYS:
            raise S16InputError("E_EXT_FIELD", "ext")
        if pid not in by:
            unknown.append(str(pid))
            continue
        change: dict[str, Any] = {}
        label = entry.get("liability_class") or entry.get("age_band")
        if label is not None:
            change["liability_class"] = str(label)
        if entry.get("mz_twin_of") is not None:
            change["mz_twin_of"] = str(entry["mz_twin_of"])
        updates[pid] = change
    persons = tuple(replace(p, **updates.get(p.id, {})) for p in pedigree.persons)
    checks = []
    if unknown:
        shown = tuple(sorted(set(echo_safe(unknown))))
        checks.append(Check("W_EXT_UNKNOWN_ID", "warn", shown, "extension data names an id that is not in the pedigree; it was skipped",
                            "check the ids in ext against the family block"))
    return Pedigree(pedigree.family_id, persons, pedigree.proband, pedigree.declared_consanguinity), checks


__all__ = [
    "DEFAULT_CLASS", "FAMILY_PARSE_CODES", "PED_PARSE_CODES", "apply_ext", "members_to_pedigree", "parse_family", "parse_ped", "read_family",
]
