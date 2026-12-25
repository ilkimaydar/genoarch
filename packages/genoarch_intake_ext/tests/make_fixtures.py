"""Builds the SYNTHETIC reference asset and the worked-example form of the package, byte for byte, from code in this file.

`python -m tests.make_fixtures` (run from the package folder) rewrites the three files; a test regenerates them in memory and compares, so a stale file is a
failure. Everything is invented: the sequences come from a small fixed generator, the accessions and gene names are made up, no real person is described.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
PACKAGE_DIR = HERE.parent
NOTICE = "SYNTHETIC, not a real person"
REFERENCE_PATH = HERE / "fixtures" / "synthetic_reference.synthetic.json"
FORM_PATH = PACKAGE_DIR / "examples" / "example_incomplete.synthetic.json"
GOLDEN_PATH = PACKAGE_DIR / "examples" / "example_incomplete.golden.json"


def sequence(length: int, seed: int) -> str:
    """A fixed pseudo-random A, C, G, T string from a linear congruential generator (no library, no clock): the same text on every machine."""
    out, state = [], seed
    for _ in range(length):
        state = (state * 1103515245 + 12345) % (2**31)
        out.append("ACGT"[(state >> 16) & 3])
    return "".join(out)


def reference_asset() -> dict[str, Any]:
    """Two invented contigs, GENEA on the plus strand of the first and GENEB on the minus strand of the second, both transcripts pinned."""
    return {
        "synthetic_notice": NOTICE,
        "synthetic": True,
        "label": "SYNTHETIC: every sequence, accession and gene is invented; no real reference, transcript or person is used.",
        "build": "GRCh38",
        "pinned_set": ["NM_999000001.1", "NM_999000002.1"],
        "contigs": [
            {"accession": "NC_999000001.1", "key_name": "1", "length": 400, "sequence": sequence(400, 11)},
            {"accession": "NC_999000002.1", "key_name": "2", "length": 400, "sequence": sequence(400, 29)},
        ],
        "transcripts": [
            {"accession": "NM_999000001.1", "gene": "GENEA", "contig": "NC_999000001.1", "strand": "+", "exons": [[21, 120], [171, 270], [301, 380]],
             "cds_start_tx": 11, "cds_end_tx": 253, "mane": "select"},
            {"accession": "NM_999000002.1", "gene": "GENEB", "contig": "NC_999000002.1", "strand": "-", "exons": [[21, 120], [171, 270], [301, 380]],
             "cds_start_tx": 11, "cds_end_tx": 253, "mane": "select"},
        ],
        "genes": [{"symbol": "GENEA", "hgnc_id": "SYN-HGNC:0101"}, {"symbol": "GENEB", "hgnc_id": "SYN-HGNC:0102"}],
    }


def _complement(base: str) -> str:
    return {"A": "T", "C": "G", "G": "C", "T": "A"}[base]


def _c_change(asset: dict[str, Any], transcript: int, c_position: int) -> str:
    """`c.<position><ref>><alt>` for a coding position of a transcript of the asset: the reference base is read from the sequence, the alternative is the next
    letter."""
    tx = asset["transcripts"][transcript]
    contig = next(c for c in asset["contigs"] if c["accession"] == tx["contig"])
    remaining = tx["cds_start_tx"] + c_position - 1
    exons = tx["exons"] if tx["strand"] == "+" else tx["exons"][::-1]
    for a, b in exons:
        size = b - a + 1
        if remaining <= size:
            g = a + remaining - 1 if tx["strand"] == "+" else b - remaining + 1
            ref = contig["sequence"][g - 1]
            ref = ref if tx["strand"] == "+" else _complement(ref)
            alt = "ACGT"[("ACGT".index(ref) + 1) % 4]
            return f"{tx['accession']}:c.{c_position}{ref}>{alt}"
        remaining -= size
    raise ValueError("position beyond the transcript")


def example_form() -> dict[str, Any]:
    """The worked example: an infantile-onset case with a 2014 panel (variants of uncertain significance only), a 2019 exome of unknown build and coverage,
    two reported changes written as c. on invented transcripts and one on another assembly, unknown parents and an ancestry statement taken from a lab."""
    asset = reference_asset()
    case = {
        "schema_version": "2.0", "case_id": "case_synth00002", "created_year": 2026, "knowledge_asof": "2026-12-23", "f1_case_ref": "SYNTH-INCOMPLETE-0002",
        "phenotype_terms": [
            {"hpo_id": "HP:0001250", "status": "present"}, {"hpo_id": "HP:0001263", "status": "present"}, {"hpo_id": "HP:0001252", "status": "present"},
            {"hpo_id": "HP:0000365", "status": "excluded"},
        ],
        "onset_hpo": None, "sex": "M", "assembly": "GRCh38", "inheritance_models": ["unknown"], "variants": [],
        "prior_tests_status": "LISTED",
        "prior_tests": [
            {"test_id": "T01", "method": "TARGETED_PANEL", "analysis_scope": "GENE_PANEL", "gene_count": "100_TO_999", "setting": "UNKNOWN",
             "report_year": 2014, "result": "VUS_ONLY", "genome_build": "GRCh37", "design": "PROBAND_ONLY", "reanalysis": "NONE_SINCE_REPORT",
             "data_available": ["REPORT_ON_FILE"], "coverage": "REPORT_STATEMENT"},
            {"test_id": "T02", "method": "EXOME", "analysis_scope": "EXOME_OR_GENOME_WIDE", "gene_count": "NOT_APPLICABLE", "setting": "UNKNOWN",
             "report_year": 2019, "result": "NEGATIVE", "genome_build": "UNKNOWN", "design": "UNKNOWN", "reanalysis": "NONE_SINCE_REPORT", "data_available": [],
             "coverage": "UNKNOWN"},
        ],
        "requested_stages": ["case_intake"],
    }
    intake = {
        "schema_version": "1.0", "f1_gate": "OPEN", "intake_year": 2026, "phenotyping": {"source": "CLINICIAN_CODED", "last_review_year": 2021},
        "prior_variants_status": "LISTED",
        "prior_variants": [
            {"variant_id": "V01", "test_id": "T01", "gene": "GENEA", "hgvs_g": None, "hgvs_c": _c_change(asset, 0, 31), "assembly": "UNKNOWN",
             "reported_class": "UNCERTAIN_SIGNIFICANCE", "zygosity": "HET", "origin": "UNKNOWN", "reported_gene_moi": "AR", "lab_phenotype_fit": "NOT_STATED"},
            {"variant_id": "V02", "test_id": "T01", "gene": "GENEB", "hgvs_g": None, "hgvs_c": _c_change(asset, 1, 40), "assembly": "UNKNOWN",
             "reported_class": "UNCERTAIN_SIGNIFICANCE", "zygosity": "HET", "origin": "UNKNOWN", "reported_gene_moi": "AR", "lab_phenotype_fit": "NOT_STATED"},
            {"variant_id": "V03", "test_id": "T01", "gene": "GENEC", "hgvs_g": "chr3:g.5000A>G", "hgvs_c": None, "assembly": "GRCh37",
             "reported_class": "UNCERTAIN_SIGNIFICANCE", "zygosity": "HET", "origin": "UNKNOWN", "reported_gene_moi": "AR", "lab_phenotype_fit": "NOT_STATED"},
        ],
        "family": {"parents_available": "UNKNOWN", "affected_relatives": "UNKNOWN", "parental_consanguinity": "UNKNOWN", "pedigree": "UNKNOWN"},
        "samples": {"proband_dna": "UNKNOWN", "proband_rna_or_tissue": "UNKNOWN", "parent_dna": "UNKNOWN", "affected_relative_dna": "UNKNOWN",
                    "resampling_possible": "UNKNOWN"},
        "ancestry_status": "DECLARED_FROM_LAB",
    }
    return {
        "synthetic_notice": NOTICE, "case_spec": case, "intake": intake, "declines": [{"key": "parents"}], "reference": asset,
        "snapshot": {"snapshot_id": "synthetic-snapshot-1", "released": "2026-12-01"}, "run_utc": "2026-12-25T00:00:00Z",
    }


def dumps(value: Any) -> str:
    """Stable text of a JSON value: sorted keys, two-space indent, a final line feed."""
    return json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True) + "\n"


def main() -> int:
    from genoarch_intake_ext.assessment import assess_document, assessment_text

    REFERENCE_PATH.write_text(dumps(reference_asset()), encoding="utf-8")
    form = example_form()
    FORM_PATH.write_text(dumps(form), encoding="utf-8")
    GOLDEN_PATH.write_text(assessment_text(assess_document(form)), encoding="utf-8")
    return 0


if __name__ == "__main__":
    import sys

    sys.path.insert(0, str(PACKAGE_DIR))
    import conftest  # noqa: F401  (puts the sibling packages on sys.path)

    raise SystemExit(main())
