"""Builds the SYNTHETIC example set of the Step 10 package: coordinate tables, two hand-built calibrator artefacts, seven cases and their golden outputs.

Run from anywhere:  python3 build_examples.py   (rewrites the files next to this script; rerunning changes nothing)

Everything here is invented. Gene symbols SYNG1 to SYNG7, accessions P0SYN1 to P0SYN7, entries 0SYN, 0SYM, 0SYZ, ligand LIG-SYN and every number are made
up to exercise the logic; none of it is real data and no coordinate is the coordinate of a real structure (the models are ideal helices drawn by formula).
The two artefacts are hand-built: their scores are invented so that the gate has something to apply, and say nothing about real structures.
"""

import hashlib
import json
import math
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
PACKAGES = HERE.parent.parent
for entry in (HERE.parent, PACKAGES / "genoarch_schema", PACKAGES / "genoarch_prov", PACKAGES / "genoarch_resources"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from genoarch_structure.calibration import Bin, Calibrator, Stratum  # noqa: E402
from genoarch_structure.evidence import CaAtom, CaTable, format_ca_tsv  # noqa: E402
from genoarch_structure.harness import HEADER, format_rows, golden_text, load_case, run_case, selfcheck  # noqa: E402

AA20 = "ACDEFGHIKLMNPQRSTVWY"
ASOF = "2026-06-30"
SNAPSHOT = "2026-06-24"
C1_ID = "SYN-CAL-PLDDT-0"
C2_ID = "SYN-CAL-SITE-0"


def synth_sequence(length: int, seed: str, fixed: dict[int, str]) -> str:
    """A reproducible invented sequence of the 20 standard letters, with the given positions forced."""
    letters = [AA20[hashlib.sha256(f"{seed}:{i}".encode()).digest()[0] % 20] for i in range(1, length + 1)]
    for position, aa in fixed.items():
        letters[position - 1] = aa
    return "".join(letters)


def helix_table(sequence: str, plddt) -> CaTable:
    """C-alpha atoms on an ideal helix (radius 2.3, rise 1.5, 100 degrees per residue): invented geometry, two decimals."""
    atoms = []
    for i, aa in enumerate(sequence):
        angle = math.radians(100.0 * i)
        value = plddt(i + 1)
        atoms.append(CaAtom(position=i + 1, aa=aa, x=round(2.3 * math.cos(angle), 2), y=round(2.3 * math.sin(angle), 2), z=round(1.5 * i, 2), plddt=value))
    return CaTable(atoms=atoms)


def stratum(q: float) -> Stratum:
    """19 invented scores whose 18th (the one used at alpha 0.10) is exactly q."""
    scores = [round(q - 0.5 + 0.02 * i, 4) for i in range(17)] + [q, round(q + 0.1, 4)]
    return Stratum(n=19, scores=sorted(scores))


def c1_artefact() -> Calibrator:
    knots = [(0.0, 0.02), (38.5, 0.12), (50.0, 0.2), (70.0, 0.6), (90.0, 0.93), (100.0, 0.99)]
    bins = [
        Bin(name="very_low", lower=0, upper=50, low=True),
        Bin(name="low", lower=50, upper=70, low=True),
        Bin(name="confident", lower=70, upper=90),
        Bin(name="very_high", lower=90, upper=100),
    ]
    offsets = {"very_low": 0.08, "low": 0.10, "confident": 0.06, "very_high": 0.02}
    predictors = ("alphafold_db", "user_upload:alphafold_server")
    strata = {f"{p}|{band}|{flag}": stratum(q) for p in predictors for band, q in offsets.items() for flag in ("long", "short")}
    return Calibrator(
        calibration_id=C1_ID,
        synthetic=True,
        estimand="p_local_lddt_ge_tau",
        tau=0.7,
        window_angstrom=10.0,
        method="isotonic knots and split-conformal lower bound per Mondrian stratum (hand-built, SYNTHETIC)",
        data="SYNTHETIC: knots and 19 scores per stratum are invented; no real structure was used",
        created=date(2026, 12, 25),
        curves={p: knots for p in predictors},
        bins={"plddt": bins},
        strata=dict(sorted(strata.items())),
    )


def c2_artefact() -> Calibrator:
    curves = {"p2rank": [(0.0, 0.05), (6.1, 0.41), (15.0, 0.8)], "fpocket": [(0.0, 0.05), (0.33, 0.41), (1.0, 0.8)]}
    bins = [Bin(name="small", lower=1, upper=8), Bin(name="large", lower=8, upper=300)]
    strata = {f"{d}|{tier}|{size}": stratum(0.11) for d in curves for tier in ("E1", "E2", "M", "U") for size in ("small", "large")}
    return Calibrator(
        calibration_id=C2_ID,
        synthetic=True,
        estimand="p_true_ligand_site",
        method="isotonic knots and split-conformal lower bound per Mondrian stratum (hand-built, SYNTHETIC)",
        data="SYNTHETIC: knots and 19 scores per stratum are invented; no real structure was used",
        created=date(2026, 12, 25),
        curves=curves,
        bins={"size": bins},
        strata=dict(sorted(strata.items())),
    )


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=True) + "\n", encoding="utf-8")


def mapping_row(position: int, aa: str | None, observed: bool = True) -> dict:
    return {"uniprot_position": position, "author_residue_number": position if observed else None, "structure_aa": aa if observed else None}


def pdb(entry: str, rank: int, resolution: float | None, released: str, rows: list[dict], **extra) -> dict:
    base = {
        "entry_id": entry,
        "source_rank": rank,
        "method_class": "xray",
        "method": "X-ray diffraction",
        "resolution_A": resolution,
        "initial_release_date": released,
        "mapped_uniprot": extra.pop("mapped", "P0SYN1"),
        "uniprot_range": extra.pop("range", [20, 340]),
        "observed_fraction": extra.pop("fraction", None),
        "mapping": rows,
        "engineered_positions": [],
    }
    base.update(extra)
    return base


def case_doc(note: str, inp: dict, evidence: dict, calibrators: list[str]) -> dict:
    return {
        "header": HEADER,
        "synthetic": True,
        "note": note,
        "input": inp,
        "evidence": evidence,
        "calibrators": [f"calibrators/{name}.synthetic.json" for name in calibrators],
    }


def uniprot(accession: str, gene: str, sequence: str) -> dict:
    return {"accession": accession, "gene_symbol": gene, "sequence": sequence, "retrieved": SNAPSHOT}


def base_input(case_id: str, accession: str, residues: list[dict], **extra) -> dict:
    out = {
        "case_id": case_id,
        "knowledge_asof": ASOF,
        "alpha": 0.10,
        "target": {"uniprot": accession, "taxid": 9606},
        "residues": residues,
        "allow_prediction": True,
        "max_prediction_credits": 240,
    }
    out.update(extra)
    return out


def build(target: Path = HERE) -> None:
    """Write the whole example set into `target` (by default the folder of this script)."""
    write_json(target / "calibrators" / f"{C1_ID}.synthetic.json", c1_artefact().model_dump(mode="json"))
    write_json(target / "calibrators" / f"{C2_ID}.synthetic.json", c2_artefact().model_dump(mode="json"))
    cases: dict[str, dict] = {}

    # 1. Answered: an experimental entry of tier E1, an observed-ligand site and a consensus pocket below the threshold (mirrors the spec's answered fixture).
    seq1 = synth_sequence(340, "SYNG1", {212: "R"})
    (target / "coords").mkdir(exist_ok=True)
    (target / "coords" / "AF-P0SYN1-F1.ca.tsv").write_text(format_ca_tsv(helix_table(seq1, lambda i: 90.0)), encoding="utf-8")
    cases["case01_answered_experimental"] = case_doc(
        "SYNTHETIC. An experimental entry covers residue 212 (tier E1), so the model is not needed. The site list holds an observed-ligand site "
        "and a detector consensus "
        "below the threshold. The numbers follow the specification's own invented answered fixture.",
        base_input("SYN-S10-0001", "P0SYN1", [{"position": 212, "ref_aa": "R", "alt_aa": "W"}]),
        {
            "uniprot": uniprot("P0SYN1", "SYNG1", seq1),
            "pdb_snapshot": SNAPSHOT,
            "sifts_snapshot": SNAPSHOT,
            "pdb_candidates": [
                pdb("0SYN:A", 1, 1.9, "2024-03-13", [mapping_row(212, "R")], fraction=0.93),
                pdb("0SYM:A", 2, 2.1, "2023-05-02", [mapping_row(212, None, observed=False)]),
            ],
            "afdb_candidates": [
                {
                    "entry_id": "AF-P0SYN1-F1@v6",
                    "accession": "P0SYN1",
                    "version": 6,
                    "latest_version": 6,
                    "all_versions": [1, 2, 3, 4, 5, 6],
                    "model_created": "2025-08-01",
                    "uniprot_range": [1, 340],
                    "coordinates_file": "coords/AF-P0SYN1-F1.ca.tsv",
                }
            ],
            "ligand_contacts": [
                {"entry_id": "0SYN:A", "released": "2024-03-13", "ligand_id": "LIG-SYN", "contact_residues": [208, 210, 212, 245, 247, 301]},
                {"entry_id": "0SYN:A", "released": "2024-03-13", "ligand_id": "ADD-SYN", "contact_residues": [150, 151]},
            ],
            "ligand_exclusion": ["ADD-SYN"],
            "pockets": [
                {"pocket_id": "p2r-1", "detector": "p2rank", "native_score": 14.2, "residues": [208, 210, 212, 245]},
                {"pocket_id": "fpk-1", "detector": "fpocket", "native_score": 0.52, "residues": [210, 212, 247, 301]},
                {"pocket_id": "p2r-2", "detector": "p2rank", "native_score": 6.1, "residues": [96, 99, 100, 133, 135]},
                {"pocket_id": "fpk-2", "detector": "fpocket", "native_score": 0.33, "residues": [99, 100, 133]},
            ],
        },
        [C2_ID],
    )

    # 2. Structure stop: no experimental entry, a model with low confidence at the residue (mirrors the spec's abstained fixture).
    seq2 = synth_sequence(410, "SYNG2", {88: "G"})
    (target / "coords" / "AF-P0SYN2-F1.ca.tsv").write_text(
        format_ca_tsv(helix_table(seq2, lambda i: 38.5 if 82 <= i <= 94 else 60.0 + (i % 7))), encoding="utf-8"
    )
    cases["case02_stop_low_confidence_model"] = case_doc(
        "SYNTHETIC. No experimental entry maps residue 88 with coordinates; the model is low confidence there, so the gate stops at the structure "
        "and no detector runs.",
        base_input("SYN-S10-0002", "P0SYN2", [{"position": 88, "ref_aa": "G", "alt_aa": "D"}]),
        {
            "uniprot": uniprot("P0SYN2", "SYNG2", seq2),
            "pdb_snapshot": SNAPSHOT,
            "sifts_snapshot": SNAPSHOT,
            "pdb_candidates": [],
            "afdb_candidates": [
                {
                    "entry_id": "AF-P0SYN2-F1@v6",
                    "accession": "P0SYN2",
                    "method": "AlphaFold Monomer v2.0 pipeline",
                    "version": 6,
                    "latest_version": 6,
                    "all_versions": [1, 2, 3, 4, 5, 6],
                    "model_created": "2025-08-01",
                    "uniprot_range": [1, 410],
                    "coordinates_file": "coords/AF-P0SYN2-F1.ca.tsv",
                }
            ],
            "pockets": [{"pocket_id": "p2r-9", "detector": "p2rank", "native_score": 9.9, "residues": [84, 88, 90]}],
        },
        [C1_ID],
    )

    # 3. Numbering stop: the query's amino acid differs from the reference sequence at that position.
    seq3 = synth_sequence(80, "SYNG3", {40: "L"})
    cases["case03_stop_reference_mismatch"] = case_doc(
        "SYNTHETIC. The query says alanine at position 40; the reference sequence has leucine there, so the numbering cannot be trusted "
        "and nothing is selected.",
        base_input("SYN-S10-0003", "P0SYN3", [{"position": 40, "ref_aa": "A", "alt_aa": "V"}]),
        {"uniprot": uniprot("P0SYN3", "SYNG3", seq3), "pdb_snapshot": SNAPSHOT, "sifts_snapshot": SNAPSHOT},
        [],
    )

    # 4. No structure at all among the supplied candidates.
    seq4 = synth_sequence(200, "SYNG4", {100: "S"})
    cases["case04_stop_no_structure"] = case_doc(
        "SYNTHETIC. No experimental entry and no model were supplied for the target; prediction is not built in this package, "
        "so the run stops with no_structure.",
        base_input("SYN-S10-0004", "P0SYN4", [{"position": 100, "ref_aa": "S", "alt_aa": "P"}]),
        {"uniprot": uniprot("P0SYN4", "SYNG4", seq4), "pdb_snapshot": SNAPSHOT, "sifts_snapshot": SNAPSHOT},
        [],
    )

    # 5. Site stop: the structure passes (tier E1) but no site reaches the threshold; the candidates are listed for display only.
    seq5 = synth_sequence(150, "SYNG5", {33: "K"})
    cases["case05_stop_no_site_above_threshold"] = case_doc(
        "SYNTHETIC. The experimental entry passes; the only site is a detector consensus whose calibrated lower bound is below the error budget, "
        "so the site stage stops.",
        base_input("SYN-S10-0005", "P0SYN5", [{"position": 33, "ref_aa": "K", "alt_aa": "E"}]),
        {
            "uniprot": uniprot("P0SYN5", "SYNG5", seq5),
            "pdb_snapshot": SNAPSHOT,
            "sifts_snapshot": SNAPSHOT,
            "pdb_candidates": [pdb("0SYN:B", 1, 2.0, "2025-02-10", [mapping_row(33, "K")], mapped="P0SYN5", range=[1, 150], fraction=0.88)],
            "ligand_exclusion": [],
            "pockets": [
                {"pocket_id": "p2r-5", "detector": "p2rank", "native_score": 6.1, "residues": [30, 33, 35, 60]},
                {"pocket_id": "fpk-5", "detector": "fpocket", "native_score": 0.33, "residues": [33, 35, 61]},
            ],
        },
        [C2_ID],
    )

    # 6. A bring-your-own structure from a hosted web predictor: class D, taint, shown with confidence, refused downstream.
    seq6 = synth_sequence(60, "SYNG6", {30: "E"})
    (target / "coords" / "upload-0001.ca.tsv").write_text(format_ca_tsv(helix_table(seq6, lambda i: 95.0)), encoding="utf-8")
    inp6 = base_input(
        "SYN-S10-0006",
        "P0SYN6",
        [{"position": 30, "ref_aa": "E", "alt_aa": "K"}],
        user_structure={"file_ref": "upload-0001", "origin": "alphafold_server", "declared_terms": []},
    )
    cases["case06_user_upload_tainted"] = case_doc(
        "SYNTHETIC. The only structure is an upload tagged as coming from a hosted web predictor: licence class D, "
        "the taint no_docking_screening, never persisted.",
        inp6,
        {
            "uniprot": uniprot("P0SYN6", "SYNG6", seq6),
            "pdb_snapshot": SNAPSHOT,
            "sifts_snapshot": SNAPSHOT,
            "user_candidate": {"file_ref": "upload-0001", "uniprot_range": [1, 60], "coordinates_file": "coords/upload-0001.ca.tsv"},
            "curated_features": [{"feature_type": "binding", "residues": [28, 30, 31]}],
        },
        [C1_ID],
    )

    # 7. As-of: an entry released after the as-of date is not used; the model postdates the as-of date, so the date is approximate.
    seq7 = synth_sequence(100, "SYNG7", {50: "L"})
    (target / "coords" / "AF-P0SYN7-F1.ca.tsv").write_text(format_ca_tsv(helix_table(seq7, lambda i: 96.0)), encoding="utf-8")
    cases["case07_asof_filter_and_model"] = case_doc(
        "SYNTHETIC. The only experimental entry was released after the as-of date and is dropped; the model was created after it too, so asof_exact is false.",
        base_input("SYN-S10-0007", "P0SYN7", [{"position": 50, "ref_aa": "L", "alt_aa": "P"}]),
        {
            "uniprot": uniprot("P0SYN7", "SYNG7", seq7),
            "pdb_snapshot": SNAPSHOT,
            "sifts_snapshot": SNAPSHOT,
            "pdb_candidates": [pdb("0SYZ:A", 1, 1.8, "2026-09-01", [mapping_row(50, "L")], mapped="P0SYN7", range=[1, 100], fraction=0.9)],
            "afdb_candidates": [
                {
                    "entry_id": "AF-P0SYN7-F1@v6",
                    "accession": "P0SYN7",
                    "version": 6,
                    "latest_version": 6,
                    "all_versions": [1, 2, 3, 4, 5, 6],
                    "model_created": "2026-08-15",
                    "uniprot_range": [1, 100],
                    "coordinates_file": "coords/AF-P0SYN7-F1.ca.tsv",
                }
            ],
            "curated_features": [{"feature_type": "binding", "residues": [48, 50, 51]}],
        },
        [C1_ID],
    )

    for name, doc in cases.items():
        write_json(target / f"{name}.synthetic.json", doc)
    for name in cases:
        result = run_case(load_case(target / f"{name}.synthetic.json"))
        (target / "golden").mkdir(exist_ok=True)
        (target / "golden" / f"{name}.golden.json").write_text(golden_text(result), encoding="utf-8")
    (target / "selfcheck.out.txt").write_text(format_rows(selfcheck(target)), encoding="utf-8")


if __name__ == "__main__":
    build(HERE)
    print("examples rebuilt in", HERE)
