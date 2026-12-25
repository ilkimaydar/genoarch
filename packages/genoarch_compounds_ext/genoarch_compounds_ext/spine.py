"""Parent and salt normaliser and the identifier spine for S11 (backlog S11 B6).

S11 section 4 (M2) says salts collapse to the ChEMBL parent, and section 7 says why: one drug can be three entities in ChEMBL, and a stage word on a salt
form (a withdrawal) must never become the compound's US status, which comes only from Drugs@FDA. This module takes molecule records that a caller supplies
(an `integration shim` for the ChEMBL molecule and hierarchy tables; the field names are UNVERIFIED) and returns one spine row per parent: the identifiers
that S12 (document and assay keys), S14 (UNII and application numbers) and the 12a, 12b and 14a rows need, with the member entities listed.

The crosswalk to other identifier systems (the UniChem lane) is LICENCE-flagged in the backlog ("re-read UniChem terms"): it is read from a fixture only,
every row it adds says `via: crosswalk_fixture`, and the terms stay UNVERIFIED. Nothing here calls a service or reads a structure: a structure string is
not a field of any model of this package.
"""

import re
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from pydantic import BaseModel, ConfigDict, Field, field_validator

_CHEMBL_OR_SYN = r"^(CHEMBL[0-9]+|SYN-[A-Z0-9][A-Z0-9-]{0,30})$"
_INCHIKEY = re.compile(r"^[A-Z]{14}-[A-Z]{10}-[A-Z]$")  # the shape of an InChIKey: 14 + 10 + 1 characters; the first block is the 14-letter part
MAX_CHAIN = 5  # a parent link followed more than this many times is a loop or a corrupt table
ROLE = "repurposing"  # the S14 compound reference needs a role that S11 does not emit (TH28, IFC03-A06 and A10); the adapter supplies this one (UNVERIFIED)


class SpineError(ValueError):
    """A molecule table that cannot be normalised. The message names the rule and never repeats the offending value."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class MoleculeRecord(BaseModel):
    """Integration shim for one row of the ChEMBL molecule and hierarchy tables. Field names are UNVERIFIED against the live tables."""

    model_config = ConfigDict(frozen=True, extra="ignore", hide_input_in_errors=True)

    molecule_chembl: str = Field(pattern=_CHEMBL_OR_SYN)
    parent_chembl: Optional[str] = Field(default=None, pattern=_CHEMBL_OR_SYN)  # None means the table gives no parent for this entity
    pref_name: Optional[str] = Field(default=None, pattern=r"^[A-Za-z0-9][A-Za-z0-9 ._,'()+-]{0,79}$")
    inchikey: Optional[str] = None
    max_phase: Optional[int] = Field(default=None, ge=0, le=4)
    # an Open Targets style stage on this entity: kept for display, never read as status
    stage_word: Optional[str] = Field(default=None, pattern=r"^[A-Z_]{2,40}$")
    unii: Optional[str] = Field(default=None, pattern=r"^[A-Z0-9]{10}$")
    applications: List[str] = Field(default_factory=list)

    @field_validator("inchikey")
    @classmethod
    def _key_shape(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and not _INCHIKEY.match(value):
            raise ValueError("inchikey shape")
        return value

    @field_validator("applications")
    @classmethod
    def _application_shape(cls, values: List[str]) -> List[str]:
        for item in values:
            if not re.fullmatch(r"(NDA|BLA|ANDA)[0-9]{6}", item):
                raise ValueError("application number shape")
        return sorted(set(values))


class CrosswalkRow(BaseModel):
    """One row of an identifier crosswalk read from a fixture (UniChem terms are UNVERIFIED, so no live read exists)."""

    model_config = ConfigDict(frozen=True, extra="ignore", hide_input_in_errors=True)

    parent_chembl: str = Field(pattern=_CHEMBL_OR_SYN)
    unii: Optional[str] = Field(default=None, pattern=r"^[A-Z0-9]{10}$")
    applications: List[str] = Field(default_factory=list)


@dataclass(frozen=True)
class SpineRow:
    """One compound by its parent: identifiers, member entities and the maximum phase of the parent entity (a stage word of a salt never sets it)."""

    parent_chembl: str
    name: Optional[str]
    inchikey: Optional[str]
    members: Tuple[str, ...]
    max_phase: Optional[int]
    unii: Optional[str]
    applications: Tuple[str, ...]
    ignored_stage_words: Tuple[str, ...]
    via: Tuple[str, ...] = field(default_factory=tuple)

    @property
    def inchikey_first_block(self) -> Optional[str]:
        """The 14-letter connectivity block, used to remove overlap with a training set (SB10 section 4, audit before use)."""
        return self.inchikey.split("-")[0] if self.inchikey else None

    def as_dict(self) -> Dict[str, Any]:
        """JSON-ready form."""
        return {
            "parent_chembl": self.parent_chembl,
            "name": self.name,
            "inchikey": self.inchikey,
            "inchikey_first_block": self.inchikey_first_block,
            "members": list(self.members),
            "max_phase": self.max_phase,
            "unii": self.unii,
            "applications": list(self.applications),
            "ignored_stage_words": list(self.ignored_stage_words),
            "via": list(self.via),
        }


def resolve_parent(molecule: str, parents: Mapping[str, Optional[str]]) -> str:
    """Follow parent links to the root. A missing link makes the entity its own parent; a loop or a chain longer than `MAX_CHAIN` raises PARENT_CYCLE."""
    seen = [molecule]
    current = molecule
    while True:
        nxt = parents.get(current)
        if nxt is None or nxt == current:
            return current
        if nxt in seen or len(seen) > MAX_CHAIN:
            raise SpineError("PARENT_CYCLE")
        seen.append(nxt)
        current = nxt


def build_spine(records: Iterable[Any], crosswalk: Sequence[Any] = ()) -> List[SpineRow]:
    """Collapse molecule records to one row per parent, ordered by parent id.

    The parent's own record sets the name, InChIKey and maximum phase; a salt entity contributes only its id, its UNII or application numbers when the parent
    has none, and its stage word, which is listed under `ignored_stage_words` and never read as status. Two records for one molecule id with different parents
    raise PARENT_CONFLICT. `crosswalk` rows add identifiers that a parent lacks and say so in `via`.
    """
    items = [r if isinstance(r, MoleculeRecord) else MoleculeRecord.model_validate(r) for r in records]
    parents: Dict[str, Optional[str]] = {}
    for rec in items:
        if rec.molecule_chembl in parents and parents[rec.molecule_chembl] != rec.parent_chembl:
            raise SpineError("PARENT_CONFLICT")
        parents[rec.molecule_chembl] = rec.parent_chembl
    by_id = {rec.molecule_chembl: rec for rec in items}
    groups: Dict[str, List[MoleculeRecord]] = {}
    for rec in items:
        groups.setdefault(resolve_parent(rec.molecule_chembl, parents), []).append(rec)
    extra: Dict[str, List[CrosswalkRow]] = {}
    for row in crosswalk:
        cw = row if isinstance(row, CrosswalkRow) else CrosswalkRow.model_validate(row)
        extra.setdefault(cw.parent_chembl, []).append(cw)
    rows: List[SpineRow] = []
    for parent in sorted(groups):
        members = sorted({m.molecule_chembl for m in groups[parent]} | {parent})
        root = by_id.get(parent)
        unii = root.unii if root else None
        applications = set(root.applications) if root else set()
        via: List[str] = []
        for m in groups[parent]:
            if m is not root:
                if unii is None and m.unii:
                    unii = m.unii
                applications |= set(m.applications)
        for cw in extra.get(parent, []):
            if unii is None and cw.unii:
                unii = cw.unii
                via.append("crosswalk_fixture")
            added = set(cw.applications) - applications
            if added:
                applications |= added
                via.append("crosswalk_fixture")
        stage_words = sorted(
            {m.stage_word for m in groups[parent] if m.stage_word and m is not root} | ({root.stage_word} if root and root.stage_word else set())
        )
        rows.append(
            SpineRow(
                parent_chembl=parent,
                name=root.pref_name if root else None,
                inchikey=root.inchikey if root else None,
                members=tuple(members),
                max_phase=root.max_phase if root else None,
                unii=unii,
                applications=tuple(sorted(applications)),
                ignored_stage_words=tuple(stage_words),
                via=tuple(sorted(set(via))),
            )
        )
    return rows


def parent_map(rows: Sequence[SpineRow]) -> Dict[str, str]:
    """Every member entity mapped to its parent: the lookup that S11 M2 applies to mechanism and Drugs@FDA rows."""
    return {member: row.parent_chembl for row in rows for member in row.members}


def normalise_compound_ids(ids: Iterable[str], rows: Sequence[SpineRow]) -> List[str]:
    """Map ids to parents and drop repeats, in first-seen order. An id that the spine does not know is kept as it is (it is its own parent)."""
    lookup = parent_map(rows)
    seen: List[str] = []
    for item in ids:
        parent = lookup.get(item, item)
        if parent not in seen:
            seen.append(parent)
    return seen


def to_s14_compound(row: SpineRow) -> Dict[str, Any]:
    """The compound reference of Step 14 (`names`, `chembl_id`, `inchikey`, `unii`, `application_numbers`, `role`) from a spine row (VER16-21, TH28).

    S14 needs at least one name: the preferred name when there is one, else the parent id. The role is the one S11 does not emit (see `ROLE`).
    """
    out: Dict[str, Any] = {"names": [row.name or row.parent_chembl], "chembl_id": row.parent_chembl, "role": ROLE}
    if row.inchikey:
        out["inchikey"] = row.inchikey
    if row.unii:
        out["unii"] = row.unii
    if row.applications:
        out["application_numbers"] = list(row.applications)
    return out
