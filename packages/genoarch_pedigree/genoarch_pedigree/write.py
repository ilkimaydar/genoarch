"""Writers for the pedigree fields S16 names (task S16-02): PLINK PED text, a Phenopacket v2 Family block, and CaseSpec v2 members.

The R1 form writes the same `family` block it reads (S16 section 2), so every writer here has a reader in `parse.py` and a round-trip test. A pedigree that
the validator rejects is still written as given (writing is not judging); the CaseSpec writer is the exception, because it composes with
`genoarch_interop.build_pedigree`, which refuses an impossible pedigree, pseudonymises the ids (`P`, `F`, `M`, `S1` ...) and caps the size at 12.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from genoarch_interop import MAX_PEDIGREE, PedigreeError, build_pedigree
from genoarch_interop import Person as InteropPerson

from .model import Pedigree, PedigreeParseError

_PED_SEX = {"M": "1", "F": "2"}
_PED_STATUS = {"A": "2", "N": "1"}
_FAMILY_SEX = {"M": "MALE", "F": "FEMALE", "U": "UNKNOWN_SEX"}
_FAMILY_STATUS = {"A": "AFFECTED", "N": "UNAFFECTED", "?": "MISSING"}
_CASESPEC_SEX = {"M": "M", "F": "F", "U": "unknown"}
_CASESPEC_STATUS = {"A": "affected", "N": "unaffected", "?": "unknown"}
LOST_AT_CASESPEC = ("liability_class", "mz_twin_of", "declared_consanguinity")  # CaseSpec `Member` has no slot for these


def to_ped(pedigree: Pedigree, *, header: Optional[str] = None) -> str:
    """PED text, one person per line: FID IID PAT MAT SEX PHENO, 0 for an absent parent, -9 for an unknown phenotype (as in the S16 example file)."""
    lines = [f"# {header}"] if header else []
    for p in pedigree.persons:
        lines.append(" ".join((
            pedigree.family_id, p.id, p.father or "0", p.mother or "0", _PED_SEX.get(p.sex, "0"), _PED_STATUS.get(p.status, "-9"),
        )))
    return "\n".join(lines) + "\n"


def to_family(pedigree: Pedigree) -> dict[str, Any]:
    """A Phenopacket v2 Family block (snake_case keys, as the S16 example). `consanguinous_parents` (the schema's own spelling) is written only when the
    pedigree carries a declared flag: an unknown flag is left out, not written as false."""
    block: dict[str, Any] = {"id": pedigree.family_id}
    if pedigree.proband is not None:
        block["proband"] = {"id": f"{pedigree.family_id}-{pedigree.proband}", "subject": {"id": pedigree.proband}}
    if pedigree.declared_consanguinity is not None:
        block["consanguinous_parents"] = pedigree.declared_consanguinity
    block["pedigree"] = {"persons": [
        {
            "family_id": pedigree.family_id, "individual_id": p.id, "paternal_id": p.father or "0", "maternal_id": p.mother or "0",
            "sex": _FAMILY_SEX.get(p.sex, "UNKNOWN_SEX"), "affected_status": _FAMILY_STATUS.get(p.status, "MISSING"),
        }
        for p in pedigree.persons
    ]}
    return block


@dataclass(frozen=True)
class CaseSpecPedigree:
    """CaseSpec `Member` dicts sorted by pseudonym, the map from this pedigree's ids to the pseudonyms (client side only), and the fields that
    CaseSpec has no slot for."""

    members: list[dict[str, Any]]
    id_map: dict[str, str]
    lost_fields: tuple[str, ...]


def to_casespec_members(pedigree: Pedigree) -> CaseSpecPedigree:
    """Write the pedigree as CaseSpec v2 `pedigree` members through `genoarch_interop.build_pedigree` (proband `P`, its parents `F` and `M`, the rest `S1` ...).

    Raises `PedigreeParseError` when the pedigree has no proband, more than 12 people, or a structure interop refuses (repeated id, parent not listed,
    parent loop). Run the validator first to get every finding instead of the first refusal."""
    if pedigree.proband is None:
        raise PedigreeParseError("E_PROBAND_MISSING", "proband")
    if len(pedigree.persons) > MAX_PEDIGREE:
        raise PedigreeParseError("E_CAP_PEDIGREE", f"{len(pedigree.persons)} people, at most {MAX_PEDIGREE}")
    people = [
        InteropPerson(key=p.id, father=p.father, mother=p.mother, sex=_CASESPEC_SEX.get(p.sex, "unknown"), affected=_CASESPEC_STATUS.get(p.status, "unknown"))
        for p in pedigree.persons
    ]
    try:
        built = build_pedigree(people, pedigree.proband)
    except PedigreeError as error:
        raise PedigreeParseError(error.code, error.reason) from error
    lost = [name for name in LOST_AT_CASESPEC
            if (name == "declared_consanguinity" and pedigree.declared_consanguinity is not None)
            or (name == "mz_twin_of" and any(p.mz_twin_of for p in pedigree.persons))
            or (name == "liability_class" and any(p.liability_class != "adult" for p in pedigree.persons))]
    return CaseSpecPedigree(built.members, dict(built.id_map), tuple(lost))


__all__ = ["LOST_AT_CASESPEC", "CaseSpecPedigree", "to_casespec_members", "to_family", "to_ped"]
