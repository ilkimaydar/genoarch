"""Writes `example_input.synthetic.json` next to this file. Every value is invented; nothing here describes a real person, gene panel or publication.

Run from the package directory: `python examples/make_example.py`. The output is byte-stable (sorted keys, two-space indent, a final newline).
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

G2P_CSV = (
    "SYNTHETIC, not a real person\n"
    "hgnc_id,disease_id,allelic_requirement,mutation_consequence\n"
    "HGNC:1001,SYN:D1,mono,lof\n"
    "HGNC:1001,SYN:D1,mono,dn\n"
    "HGNC:1002,SYN:D2,bi,lof\n"
)
G2P_BYTES = G2P_CSV.encode("utf-8")

DOC = {
    "synthetic_notice": "SYNTHETIC, not a real person",
    "note": "Invented case for the genoarch_evidence_ext worked example. Every variant, gene, release, score, date, reviewer and citation is made up.",
    "case_id": "SYN-0620",
    "as_of": "2026-12-11",
    "run_at": "2026-12-11T09:00:00Z",
    "variants": [{"id": "1-200000100-C-T", "gene": "GENE_A", "location_class": "splice_region", "mane_transcript": "SYN-T1", "build": "GRCh38"}],
    "predictors": ["alphamissense", "revel", "spliceai", "alphagenome"],
    "constraint_rows": [{"hgnc_id": "HGNC:1001", "release": "v4.1.1", "oe_lof_upper": 0.2}, {"hgnc_id": "HGNC:1002", "release": "v4.1.1", "oe_lof_upper": 0.9}],
    "haplo_rows": [
        {"hgnc_id": "HGNC:1001", "archive_date": "2026-06-01", "hi_score": 3},
        {"hgnc_id": "HGNC:1002", "archive_date": "2026-06-01", "hi_score": 0},
    ],
    "cspec_list": [
        {"spec_id": "SYN-SPEC-0001", "gene": "GENE_A", "version": "1.0.0", "published": "2026-03-01", "status": "released"},
        {"spec_id": "SYN-SPEC-0002", "gene": "GENE_A", "version": "2.0.0", "published": "2027-02-01", "status": "released"},
    ],
    "forms": [
        {"variant": "1-200000100-C-T", "code": "PS3", "strength": "strong", "citation": "pmid:90000002", "as_of": "2026-06", "asserted_by_ref": "rev_A"},
        {"variant": "1-200000100-C-T", "code": "BS2", "strength": "strong", "citation": "pmid:90000003", "as_of": "2026-07", "asserted_by_ref": "rev_A"},
    ],
    "splice": {"release": "SYN-REL-1", "deltas": {"1-200000100-C-T": {"DS_AG": 0.31, "DS_AL": 0.02, "DS_DG": 0.0, "DS_DL": 0.0}}},
    "g2p": {
        "archives": [{"archive_date": "2026-01-05", "csv": G2P_CSV}, {"archive_date": "2026-06-01", "csv": G2P_CSV}],
        "pin": {"path": "fixtures/g2p_synthetic.csv", "sha256": hashlib.sha256(G2P_BYTES).hexdigest(), "size": len(G2P_BYTES)},
    },
    "svi": {
        "copy_a": {
            "transcriber_ref": "rev_A",
            "citation_ref": "SYN-CITE-1",
            "transcribed_on": "2026-12-01",
            "ps2": {"L_high": 4, "L_mid": 2},
            "pm6": {"L_high": 2},
            "pm3": {"1": 1, "2": 2},
        },
        "copy_b": {
            "transcriber_ref": "rev_B",
            "citation_ref": "SYN-CITE-1",
            "transcribed_on": "2026-12-02",
            "ps2": {"L_high": 4, "L_mid": 2},
            "pm6": {"L_high": 2},
            "pm3": {"1": 1, "2": 2},
        },
        "bridge": {
            "variant": "1-200000100-C-T",
            "gene": "GENE_A",
            "s02": {"state": "OK", "permits": {"denovo": True, "segregation": "n/a"}},
            "s16": {"origin": "de_novo_candidate", "segregation": {"status": "NOT_APPLICABLE"}},
            "person": {"phenotype_level": "L_mid"},
        },
    },
    "workspace": {
        "ingest_at": "2026-12-01T09:00:00Z",
        "item": {"variant": "1-200000100-C-T", "code": "PS2", "points": 2, "evidence_date": "2026-10-01", "citation_ref": "SYN-CASE-1"},
        "decision": {"actor": "rev_A", "at": "2026-12-03T10:00:00Z", "action": "accept", "reason_code": "PHENOTYPE_STATED"},
        "citation_map": {"SYN-CASE-1": "pmid:90000001"},
    },
}


def main() -> None:
    path = Path(__file__).with_name("example_input.synthetic.json")
    path.write_text(json.dumps(DOC, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
