"""Builders shared by the tests: small SYNTHETIC objects. Every protein here is invented (the letter at position n is the (n-1) mod 20 th standard letter)."""

import importlib.util
import sys
from datetime import date
from pathlib import Path

from genoarch_structure.calibration import CalibratorRegistry
from genoarch_structure.contract import ResidueQuery, S10Input
from genoarch_structure.evidence import AfdbCandidate, CaTable, MappedResidue, PdbCandidate, S10Evidence, UniProtRecord, UserCandidate

TESTS = Path(__file__).resolve().parent
FIXTURES = TESTS / "fixtures"
EXAMPLES = TESTS.parent / "examples"
AA20 = "ACDEFGHIKLMNPQRSTVWY"
SEQ = (AA20 * 8)[:150]
ASOF = date(2026, 6, 30)


def _load_builder():
    spec = importlib.util.spec_from_file_location("build_examples_for_tests", EXAMPLES / "build_examples.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


BUILDER = _load_builder()


def aa_at(position: int, sequence: str = SEQ) -> str:
    return sequence[position - 1]


def query(position: int, alt: str | None = "W", ref: str | None = None) -> ResidueQuery:
    return ResidueQuery(position=position, ref_aa=ref or aa_at(position), alt_aa=alt)


def make_input(residues=(), alpha: float = 0.10, asof: date = ASOF, accession: str = "P0SYN1", **kw) -> S10Input:
    return S10Input(case_id="SYN-T-0001", knowledge_asof=asof, alpha=alpha, target={"uniprot": accession}, residues=list(residues), **kw)


def row(position: int, observed: bool = True, aa: str | None = None) -> MappedResidue:
    return MappedResidue(
        uniprot_position=position, author_residue_number=position if observed else None, structure_aa=(aa or aa_at(position)) if observed else None
    )


def pdb(entry: str = "0SYN:A", rank: int = 1, resolution: float | None = 1.9, released: date = date(2024, 3, 13), rows=(), **kw) -> PdbCandidate:
    data = {
        "entry_id": entry,
        "source_rank": rank,
        "method_class": "xray",
        "method": "X-ray diffraction",
        "resolution_A": resolution,
        "initial_release_date": released,
        "mapped_uniprot": "P0SYN1",
        "uniprot_range": (1, 150),
        "mapping": list(rows),
    }
    data.update(kw)
    return PdbCandidate(**data)


def helix(length: int = 150, plddt=lambda i: 90.0, sequence: str = SEQ) -> CaTable:
    return BUILDER.helix_table(sequence[:length], plddt)


def afdb(entry: str = "AF-P0SYN1-F1@v6", version: int = 6, created: date = date(2025, 8, 1), length: int = 150, plddt=lambda i: 90.0, **kw) -> AfdbCandidate:
    data = {
        "entry_id": entry,
        "accession": "P0SYN1",
        "version": version,
        "latest_version": version,
        "all_versions": [version],
        "model_created": created,
        "uniprot_range": (1, length),
        "coordinates": helix(length, plddt),
    }
    data.update(kw)
    return AfdbCandidate(**data)


def user(file_ref: str = "up-1", length: int = 150, plddt=lambda i: 95.0) -> UserCandidate:
    return UserCandidate(file_ref=file_ref, uniprot_range=(1, length), coordinates=helix(length, plddt))


def evidence(**kw) -> S10Evidence:
    data = {
        "uniprot": UniProtRecord(accession="P0SYN1", gene_symbol="SYNG1", sequence=SEQ, retrieved=date(2026, 6, 24)),
        "pdb_snapshot": date(2026, 6, 24),
        "sifts_snapshot": date(2026, 6, 24),
    }
    data.update(kw)
    return S10Evidence(**data)


def registry() -> CalibratorRegistry:
    return CalibratorRegistry([BUILDER.c1_artefact(), BUILDER.c2_artefact()])
