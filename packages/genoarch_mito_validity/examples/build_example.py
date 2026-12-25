"""Builds examples/synthetic_case.json, the worked example of this package. SYNTHETIC, not a real person: every id, gene, disease, date and count is invented.

Run from the package folder:  python examples/build_example.py   (rewrites synthetic_case.json; a test checks the committed file equals this output).
The numbers follow the worked examples of the SB3 specification (SB3 sections 2 and 4): 1 of 56,434 genomes, heteroplasmy 0.06, a 40 percent deletion,
a wrap-around deletion,
a conflict between a Strong and a Limited assertion, and six records of which two are excluded as of 2021-03-01.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List

HEADER = "SYNTHETIC, not a real person"
HERE = Path(__file__).resolve().parent


def sha(label: str) -> str:
    """A stand-in file digest: the SHA-256 of a label, so the example holds no real file hash."""
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


HPO = [f"HP:90000{n:02d}" for n in range(1, 11)]  # ids outside the range of real HPO terms, so none is a real term


def section_4a() -> Dict[str, Any]:
    """Section 4a: three calls and three deletions on a synthetic genome with three synthetic genes."""
    return {
        "build": "rCRS",
        "reference_length": 16569,
        "genes": [
            {"name": "SYN_G1", "start": 3000, "end": 3900, "kind": "protein"},
            {"name": "SYN_G2", "start": 5200, "end": 6100, "kind": "protein"},
            {"name": "SYN_G3", "start": 16000, "end": 200, "kind": "tRNA"},
        ],
        "calls": [
            {"pos": 3500, "ref": "A", "alt": "G", "hf": 0.99, "tissue": "blood"},
            {"pos": 5300, "ref": "C", "alt": "T", "hf": 0.06, "tissue": "muscle"},
            {"pos": 4100, "ref": "T", "alt": "C", "hf": 0.97, "tissue": "blood", "filters": ["npg", "possible_numt"]},
        ],
        "events": [
            {"id": "DEL-5100-6200", "start": 5100, "end": 6200, "hf": 0.40, "tissue": "muscle"},
            {"id": "DEL-15900-300", "start": 15900, "end": 300, "hf": 0.30, "tissue": "muscle"},
            {"id": "DEL-3100-3300", "start": 3100, "end": 3300, "hf": 0.35, "tissue": "muscle"},
        ],
        "qc_imports": {"haplogroup": {"name": "SYN_H1", "quality": 0.9, "tool": "synthetic_importer"}, "contamination": "none"},
        "haplogroup_markers": {"SYN_H1": ["MT-9999-A-G"]},
        "frequency": {
            "source": "gnomad_v3.1",
            "n": 56434,
            "counts": {"MT-3500-A-G": 1, "MT-5300-C-T": 0, "MT-4100-T-C": 700},
            "complete": False,
            "table_digest": sha("SYNTHETIC frequency table"),
        },
        "user_evidence": [
            {"variant": "MT-3500-A-G", "code": "PS3", "strength": "strong", "citation": "SYN:2001", "form": {"assay": "cybrid"}},
            {"variant": "MT-3500-A-G", "code": "PP4", "strength": "supporting", "citation": "SYN:2002", "form": {}},
            {"variant": "MT-4100-T-C", "code": "BP4", "strength": "supporting", "citation": "SYN:2003", "form": {"predictor": "MitoTIP"}},
        ],
        "params": {"spec_id": "mtdna_mseqdr_2020", "freq_source": "gnomad_v3.1"},
    }


def gencc_rows() -> List[Dict[str, Any]]:
    """Synthetic assertion rows shaped like the SB3 4c example: GENE_A conflicts, GENE_B is fine, GENE_D has only a Supportive row."""
    rows = [
        ("GENE_A", "DIS_1", "AD", "S1", "Strong", "2023-03-01"),
        ("GENE_A", "DIS_1", "AD", "S2", "Limited", "2024-05-20"),
        ("GENE_B", "DIS_2", "AR", "S1", "Moderate", "2022-06-10"),
        ("GENE_D", "DIS_4", "AD", "S1", "Supportive", "2021-02-01"),
        ("GENE_X1", "DIS_5", "AD", "S1", "Moderate", "2022-01-01"),
        ("GENE_X1", "DIS_6", "AR", "S2", "Limited", "2022-01-01"),
        ("GENE_X2", "DIS_7", "AR", "S1", "Strong", "2022-01-01"),
        ("GENE_X2", "DIS_8", "AR", "S2", "Limited", "2022-01-01"),
    ]
    return [{"gene": g, "disease": d, "moi": m, "submitter": s, "term": t, "evaluated": e, "pmids": []} for g, d, m, s, t, e in rows]


def section_4c() -> Dict[str, Any]:
    """Section 4c: the current table, one archived snapshot and a dosage snapshot; the run is as of no date, so it reads the current table."""
    archived = [r for r in gencc_rows() if r["evaluated"] <= "2023-06-01"]
    return {
        "input": {"genes": [{"hgnc": g} for g in ("GENE_A", "GENE_B", "GENE_C", "GENE_D", "GENE_X1", "GENE_X2", "MT-SYN1")]},
        "store": {
            "rows": gencc_rows(),
            "pin": {"pin": "synthetic_gencc_pin_2025_01", "last_modified": "2025-01-15", "sha256": sha("SYNTHETIC genecc table")},
            "archives": [
                {
                    "pin_date": "2023-06-01",
                    "pin": {"pin": "synthetic_gencc_archive_2023_06", "last_modified": "2023-06-01", "sha256": sha("SYNTHETIC archive")},
                    "rows": archived,
                }
            ],
            "dosage": {
                "pin": "synthetic_dosage_pin_2025_01",
                "sha256": sha("SYNTHETIC dosage snapshot"),
                "snapshot_date": "2025-01-10",
                "genes": {"GENE_B": {"hi": "3", "ts": "0", "date_last_evaluated": "2024-02-02"}},
            },
        },
    }


def section_4d() -> Dict[str, Any]:
    """Section 4d: one gene and one protein change, as of 2021-03-01, with six synthetic records (two fall after the date)."""

    def record(rid: str, first_index: str, first_pub: str, design: str, oa: bool, basis: str, text: str, hpo: int, **extra: Any) -> Dict[str, Any]:
        base: Dict[str, Any] = {
            "id": rid,
            "first_index": first_index,
            "first_pub": first_pub,
            "design": design,
            "oa": oa,
            "match_basis": basis,
            "text": text,
            "hpo_ids": HPO[:hpo],
        }
        base.update(extra)
        return base

    records = [
        record(
            "SYN:1001", "2019-05-01", "2019-05-01", "case_report", True, "fulltext_results",
            "We describe 3 unrelated probands carrying p.Arg34Gly, seen in trans with a second allele.", 4,
        ),
        record("SYN:1002", "2020-02-01", "2020-02-01", "cohort", True, "abstract", "Five patients shared p.R34G in a single cohort.", 9, group="G1"),
        record(
            "SYN:1003", "2021-01-10", "2021-01-10", "cohort", True, "fulltext_results",
            "Five patients shared p.Arg34Gly in the published version.", 9, group="G1",
        ),
        record(
            "SYN:1004", "2018-01-01", "2018-01-01", "case_report", False, "abstract", "Two families were studied and p.Arg34Gly segregated in both.", 1,
            updated_by=[{"type": "retraction", "date": "2022-03-01"}], pubtypes=["Retracted Publication"],
        ),  # fmt: skip
        record("SYN:1005", "2021-06-01", "2021-06-01", "case_report", True, "fulltext_results", "One patient was found with p.Arg34Gly.", 5),
        record("SYN:1006", "2020-01-04", "2026-12-08", "review", True, "gene_only", "", 0),
    ]
    return {
        "input": {
            "as_of": "2021-03-01",
            "targets": [{"gene": "GENE_A", "variant": {"hgvs": "p.Arg34Gly"}}],
            "local_hpo": HPO,
            "params": {"egress": "E2", "max_records": 200},
            "egress_consent": {"ledger_id": "led_syn_0001", "level": "E2"},
            "cgr_ceiling": "E2",
        },
        "records_by_gene": {"GENE_A": records},
    }


def build() -> Dict[str, Any]:
    """The whole document; the header comes first."""
    return {
        "_header": HEADER,
        "synthetic": True,
        "case_id": "syn_case_0001",
        "note": "Invented genes, diseases, submitters, records and counts. Research use only; nothing here is a clinical result.",
        "4a": section_4a(),
        "4c": section_4c(),
        "4d": section_4d(),
    }


def main() -> None:
    """Write synthetic_case.json next to this script."""
    (HERE / "synthetic_case.json").write_text(json.dumps(build(), indent=2, ensure_ascii=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
