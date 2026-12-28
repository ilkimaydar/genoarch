"""Supplied evidence: what a retrieval layer would hand to the selection logic (offline, SYNTHETIC in every example).

The package makes no service call. The shapes below are neutral models written for this package; the real shapes of the SIFTS, RCSB, AlphaFold DB
and UniProt responses were not read in this session (UNVERIFIED), so no field here claims to mirror a service. What each field encodes comes from
section 4 of the spec: SIFTS returns a null `author_residue_number` where coordinates are absent (step 2); AlphaFold DB models carry per-residue
pLDDT (step 3); detector output is a native score per pocket (step 6).

Coordinate files are SYNTHETIC only: `parse_ca_tsv` refuses a file whose first line is not a SYNTHETIC header, so a real structure cannot be read by
accident. Only C-alpha positions are held.
"""

import re
from datetime import date
from typing import Literal

from pydantic import Field, field_validator, model_validator

from .contract import AA, Base, Prob, UniProt

SYNTHETIC_HEADER = "# SYNTHETIC, not a real person; not real coordinates"
_COLUMNS = ("position", "aa", "x", "y", "z", "plddt")
_SEQUENCE = re.compile(r"^[A-Z]+$")


class NotSyntheticError(ValueError):
    """A coordinate file without the SYNTHETIC header was offered."""


class CaAtom(Base):
    position: int = Field(ge=1)  # UniProt numbering
    aa: AA
    x: float
    y: float
    z: float
    plddt: float | None = Field(None, ge=0, le=100)  # per-residue confidence of a model; None for experimental coordinates


class CaTable(Base):
    """C-alpha atoms in UniProt numbering, sorted by position, one per position."""

    atoms: list[CaAtom]

    @field_validator("atoms")
    @classmethod
    def _sorted_unique(cls, atoms: list[CaAtom]) -> list[CaAtom]:
        positions = [a.position for a in atoms]
        if positions != sorted(set(positions)):
            raise ValueError("atoms must be sorted by position with no repeated position")
        return atoms

    def by_position(self) -> dict[int, CaAtom]:
        return {a.position: a for a in self.atoms}

    @property
    def span(self) -> tuple[int, int]:
        return (self.atoms[0].position, self.atoms[-1].position)


def parse_ca_tsv(text: str) -> CaTable:
    """Parse a SYNTHETIC C-alpha table: header line, column line `position aa x y z plddt`, then tab-separated rows (`NA` for no pLDDT).

    Raises NotSyntheticError when the first line is not the SYNTHETIC header, ValueError for any malformed row.
    """
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines or not lines[0].startswith("# SYNTHETIC"):
        raise NotSyntheticError("a coordinate file must start with a '# SYNTHETIC' header line; real coordinates are not read by this package")
    body = [ln for ln in lines[1:] if not ln.startswith("#")]
    if not body or tuple(body[0].split("\t")) != _COLUMNS:
        raise ValueError("the column line must be: " + "\t".join(_COLUMNS))
    atoms = []
    for row in body[1:]:
        cells = row.split("\t")
        if len(cells) != len(_COLUMNS):
            raise ValueError(f"row has {len(cells)} cells, expected {len(_COLUMNS)}")
        pos, aa, x, y, z, plddt = cells
        atoms.append(CaAtom(position=int(pos), aa=aa, x=float(x), y=float(y), z=float(z), plddt=None if plddt == "NA" else float(plddt)))
    return CaTable(atoms=atoms)


def format_ca_tsv(table: CaTable) -> str:
    """Write a CaTable as the SYNTHETIC text format `parse_ca_tsv` reads (fixed decimals, so the bytes are stable)."""
    rows = [SYNTHETIC_HEADER, "\t".join(_COLUMNS)]
    for a in table.atoms:
        plddt = "NA" if a.plddt is None else f"{a.plddt:.1f}"
        rows.append(f"{a.position}\t{a.aa}\t{a.x:.2f}\t{a.y:.2f}\t{a.z:.2f}\t{plddt}")
    return "\n".join(rows) + "\n"


class UniProtRecord(Base):
    """The reference sequence record. The sequence is hashed for provenance (section 4.1) and used to check numbering."""

    accession: UniProt
    gene_symbol: str | None = None  # used only to word the stop message; the S10 input carries no gene
    sequence: str
    retrieved: date
    taxid: int = 9606

    @field_validator("sequence")
    @classmethod
    def _letters(cls, value: str) -> str:
        if not _SEQUENCE.match(value):
            raise ValueError("sequence must be upper-case letters")
        return value


class MappedResidue(Base):
    """One row of the supplied mapping table: a UniProt position and what the entry holds there."""

    uniprot_position: int = Field(ge=1)
    author_residue_number: int | None = None  # None: no coordinates at this position (spec 4.2)
    structure_aa: AA | None = None  # one-letter residue the entry holds at this position; None where unobserved


class PdbCandidate(Base):
    """An experimental entry as listed by a best-structures style mapping, already limited to one chain."""

    entry_id: str  # "1ABC:A" style
    source_rank: int = Field(ge=1)  # position in the supplied best-structures list (1 = first)
    method_class: Literal["xray", "em", "nmr", "other"]
    method: str
    resolution_A: float | None = None
    initial_release_date: date
    revision_date: date | None = None
    mapped_uniprot: UniProt  # accession (and isoform) the mapping refers to
    uniprot_range: tuple[int, int]
    observed_fraction: Prob | None = None
    observation_confirmed: bool = True  # False when only a coverage count was available (SIFTS degraded, spec section 7)
    mapping: list[MappedResidue] = []
    engineered_positions: list[int] = []  # UniProt positions of engineered mutations in the entry (how a live run finds them: UNVERIFIED)


class AfdbCandidate(Base):
    """A predicted model from the structure database, with per-residue pLDDT in the coordinate table."""

    entry_id: str  # "AF-<accession>-F1@v6"
    accession: UniProt
    method: str = "AlphaFold DB model"
    version: int = Field(ge=1)
    latest_version: int = Field(ge=1)
    all_versions: list[int] = []
    model_created: date
    uniprot_range: tuple[int, int]
    coordinates: CaTable


class UserCandidate(Base):
    """The coordinates of a bring-your-own structure: always licence class D (spec section 2). The origin is read from the input, not from here."""

    file_ref: str
    uniprot_range: tuple[int, int]
    coordinates: CaTable


class LigandContact(Base):
    """Residues in contact with one ligand in one PDB entry."""

    entry_id: str
    released: date
    ligand_id: str  # chemical component id
    contact_residues: list[int]  # UniProt numbering


class CuratedFeature(Base):
    feature_type: Literal["binding", "active_site"]  # the ligand-site features of the UniProt field list in section 3
    residues: list[int]


class PocketRecord(Base):
    """One pocket from one detector, as supplied (the real output formats of P2Rank and fpocket were not read: UNVERIFIED)."""

    pocket_id: str
    detector: str  # for example "p2rank" or "fpocket"; native scores are never mixed
    native_score: float
    residues: list[int]
    origin: Literal["detector", "predicted_pose"] = "detector"  # co-fold poses are excluded from ranking (spec 4.7)

    @model_validator(mode="after")
    def _has_residues(self) -> "PocketRecord":
        if not self.residues:
            raise ValueError("a pocket needs at least one residue")
        return self


class S10Evidence(Base):
    uniprot: UniProtRecord
    pdb_snapshot: date | None = None
    sifts_snapshot: date | None = None
    unavailable_sources: list[Literal["sifts", "rcsb", "afdb"]] = []
    pdb_candidates: list[PdbCandidate] = []
    afdb_candidates: list[AfdbCandidate] = []
    user_candidate: UserCandidate | None = None
    ligand_contacts: list[LigandContact] = []
    ligand_exclusion: list[str] | None = None  # additive ligands to ignore; owner-reviewed (backlog task 8); None withholds observed-ligand sites
    curated_features: list[CuratedFeature] = []
    pockets: list[PocketRecord] = []
