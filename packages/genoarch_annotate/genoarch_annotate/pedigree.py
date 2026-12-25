"""Pedigree parsing and validation (S03 section 3 and 4.5, task S3-08).

Accepts PED rows (FID IID PAT MAT SEX PHENO) as a list of dictionaries or as text, or a Phenopacket Family (`pedigree.persons` with family, individual,
paternal and maternal ids, sex and affected status). A malformed pedigree is treated as absent with parse notes (S03 section 7). Codes beginning `PED_` are
this package's names for the structural rules (UNVERIFIED names; the rules are standard pedigree sanity checks, not a quoted list).

PLINK codes (UNVERIFIED, not read in this session): SEX 1 male, 2 female, anything else unknown; PHENO 2 affected, 1 unaffected, anything else unknown.
Phenopacket enum names MALE, FEMALE, AFFECTED, UNAFFECTED are likewise UNVERIFIED here.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

PED_CODES: Tuple[str, ...] = (
    "PED_BAD_ROW",
    "PED_BAD_SEX",
    "PED_BAD_PHENO",
    "PED_DUPLICATE_ID",
    "PED_MULTIPLE_FAMILIES",
    "PED_PARENT_UNKNOWN",
    "PED_SELF_PARENT",
    "PED_CYCLE",
    "PED_PARENT_SEX",
    "PED_PROBAND_MISSING",
)
MAX_MEMBERS = 64  # a guard against absurd input, not a spec value


@dataclass(frozen=True)
class Person:
    fid: str
    iid: str
    pat: Optional[str]
    mat: Optional[str]
    sex: int  # 1 male, 2 female, 0 unknown
    affected: Optional[bool]  # None when unknown


@dataclass(frozen=True)
class Pedigree:
    persons: Tuple[Person, ...]

    def person(self, iid: str) -> Optional[Person]:
        for item in self.persons:
            if item.iid == iid:
                return item
        return None

    def parents(self, iid: str) -> Tuple[Optional[Person], Optional[Person]]:
        """(father, mother) as persons present in the pedigree, else None."""
        child = self.person(iid)
        if child is None:
            return None, None
        return (self.person(child.pat) if child.pat else None), (self.person(child.mat) if child.mat else None)


@dataclass(frozen=True)
class PedigreeParse:
    """The parsed pedigree (None when malformed or absent) and the notes that explain why."""

    pedigree: Optional[Pedigree]
    notes: Tuple[str, ...]


def _parent(value: Any) -> Optional[str]:
    text = str(value).strip() if value is not None else "0"
    return None if text in ("", "0", "-9", "None") else text


def _rows_from_text(text: str) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        parts = stripped.split()
        if len(parts) != 6:
            raise ValueError("PED_BAD_ROW")
        rows.append(dict(zip(("FID", "IID", "PAT", "MAT", "SEX", "PHENO"), parts)))
    return rows


def _rows_from_family(raw: Mapping[str, Any]) -> List[Dict[str, Any]]:
    block = raw.get("pedigree", raw)
    persons = block.get("persons") if isinstance(block, Mapping) else None
    if not isinstance(persons, Sequence) or isinstance(persons, (str, bytes)):
        raise ValueError("PED_BAD_ROW")
    sex_of = {"MALE": 1, "FEMALE": 2}
    status_of = {"AFFECTED": 2, "UNAFFECTED": 1}
    rows = []
    for item in persons:
        if not isinstance(item, Mapping):
            raise ValueError("PED_BAD_ROW")

        def pick(snake: str, camel: str, item: Mapping[str, Any] = item) -> Any:
            return item.get(snake, item.get(camel))

        rows.append(
            {
                "FID": pick("family_id", "familyId"),
                "IID": pick("individual_id", "individualId"),
                "PAT": pick("paternal_id", "paternalId"),
                "MAT": pick("maternal_id", "maternalId"),
                "SEX": sex_of.get(str(item.get("sex", "")).upper(), 0),
                "PHENO": status_of.get(str(pick("affected_status", "affectedStatus") or "").upper(), 0),
            }
        )
    return rows


def parse_pedigree(source: Any) -> PedigreeParse:
    """Parse and structurally validate. Any structural problem gives `pedigree=None` with every note listed (S03 section 7: treated as absent)."""
    if source is None:
        return PedigreeParse(None, ())
    notes: List[str] = []
    try:
        if isinstance(source, str):
            rows = _rows_from_text(source)
        elif isinstance(source, Mapping):
            rows = _rows_from_family(source)
        elif isinstance(source, Sequence):
            rows = [dict(item) for item in source]
        else:
            raise ValueError("PED_BAD_ROW")
    except (ValueError, TypeError):
        return PedigreeParse(None, ("PED_BAD_ROW",))
    if not rows:
        return PedigreeParse(None, ("PED_BAD_ROW",))
    if len(rows) > MAX_MEMBERS:
        return PedigreeParse(None, ("PED_BAD_ROW",))
    persons: List[Person] = []
    for row in rows:
        iid, fid = row.get("IID"), row.get("FID")
        if not iid or not fid:
            notes.append("PED_BAD_ROW")
            continue
        try:
            sex = int(row.get("SEX", 0))
            pheno = int(row.get("PHENO", 0))
        except (TypeError, ValueError):
            notes.append("PED_BAD_SEX")
            continue
        if sex not in (0, 1, 2):
            notes.append("PED_BAD_SEX")
        if pheno not in (-9, 0, 1, 2):
            notes.append("PED_BAD_PHENO")
        persons.append(
            Person(str(fid), str(iid), _parent(row.get("PAT")), _parent(row.get("MAT")), sex if sex in (1, 2) else 0, {2: True, 1: False}.get(pheno))
        )
    ids = [item.iid for item in persons]
    if len(set(ids)) != len(ids):
        notes.append("PED_DUPLICATE_ID")
    if len({item.fid for item in persons}) > 1:
        notes.append("PED_MULTIPLE_FAMILIES")
    by_id = {item.iid: item for item in persons}
    for item in persons:
        for role, parent_id in (("pat", item.pat), ("mat", item.mat)):
            if parent_id is None:
                continue
            if parent_id == item.iid:
                notes.append("PED_SELF_PARENT")
            elif parent_id not in by_id:
                notes.append("PED_PARENT_UNKNOWN")
            else:
                parent = by_id[parent_id]
                if (role == "pat" and parent.sex == 2) or (role == "mat" and parent.sex == 1):
                    notes.append("PED_PARENT_SEX")
    if _has_cycle(by_id):
        notes.append("PED_CYCLE")
    if notes:
        return PedigreeParse(None, tuple(sorted(set(notes))))
    return PedigreeParse(Pedigree(tuple(persons)), ())


def _has_cycle(by_id: Mapping[str, Person]) -> bool:
    for start in by_id:
        seen = set()
        frontier = [start]
        while frontier:
            current = frontier.pop()
            person = by_id.get(current)
            if person is None:
                continue
            for parent_id in (person.pat, person.mat):
                if parent_id is None:
                    continue
                if parent_id == start:
                    return True
                if parent_id not in seen:
                    seen.add(parent_id)
                    frontier.append(parent_id)
    return False


def check_proband(pedigree: Pedigree, proband_id: str) -> Tuple[str, ...]:
    """`PED_PROBAND_MISSING` when the proband is not a member."""
    return () if pedigree.person(proband_id) else ("PED_PROBAND_MISSING",)


def sex_conflicts(pedigree: Pedigree, sex_check: Mapping[str, str]) -> int:
    """How many members have a recorded sex that disagrees with Step 2's sex check (S03 section 5, PEDIGREE_INCONSISTENT). Unknown on either side
    is no conflict."""
    wanted = {"male": 1, "female": 2}
    count = 0
    for person in pedigree.persons:
        inferred = wanted.get(sex_check.get(person.iid, "unknown"))
        if inferred is not None and person.sex in (1, 2) and inferred != person.sex:
            count += 1
    return count
