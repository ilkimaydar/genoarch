"""Builds `genoarch_privacy/data/synthetic_corpus.json`, the SYNTHETIC reference corpus used by the tests, the README example and the examples A to D.

The records are invented: counts and gene symbols mean nothing. Only the term ids are real HPO ids (so that the example of SF3 section 2 can be
reproduced); their ancestor sets and organ-system classes are copied from the repository's own HPO-derived index, which a test cross-checks.

    python tests/build_fixture_corpus.py          # rewrite the data file from web/data/index.json.gz
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(PACKAGE), str(PACKAGE.parent / "genoarch_schema")]

from genoarch_privacy.corpus import (  # noqa: E402
    CORPUS_FORMAT,
    FIXTURE_MARKER,
    FIXTURE_NAME,
    IndexOntology,
    slice_for,
)
from genoarch_privacy.data import DATA_DIR  # noqa: E402

# term names are for the reader of this file only; the data file holds ids
G, S, M = "HP:0001263", "HP:0001250", "HP:0000252"  # global developmental delay, seizure, microcephaly (the SF3 section 2 example)
HYPOTONIA, SHORT, VSD, HEARING = "HP:0001252", "HP:0004322", "HP:0001629", "HP:0000365"
SCOLIOSIS, FTT, ATAXIA, NYSTAGMUS = "HP:0002650", "HP:0001508", "HP:0001251", "HP:0000639"
GROUPS = [
    {"count": 200, "own": [G, S, M], "genes": [], "sex": "F"},
    {"count": 211, "own": [G, S, M], "genes": [], "sex": "M"},
    {"count": 7, "own": [SHORT, VSD], "genes": [], "sex": None},
    {"count": 6, "own": [FTT, VSD], "genes": [], "sex": None},
    {"count": 8, "own": [HYPOTONIA, HEARING], "genes": [], "sex": None},
    {"count": 30, "own": [SCOLIOSIS, HEARING], "genes": [], "sex": None},
    {"count": 20, "own": [ATAXIA, NYSTAGMUS], "genes": [], "sex": None},
]
SPECIAL = [{"own": [G, S, M], "genes": ["SYNTHGENE2"], "sex": None}]  # the record that a gene-bearing view of the example names


def build_document(index_path: Path) -> dict:
    ontology = IndexOntology.from_file(index_path)
    terms = {t for item in [*GROUPS, *SPECIAL] for t in item["own"]}
    onto_slice = slice_for(ontology, terms)

    def closed(own: list) -> list:
        out: set = set()
        for term in own:
            out |= onto_slice.closure_of(term) or set()
        return sorted(out)

    return {
        "format": CORPUS_FORMAT,
        "marker": FIXTURE_MARKER,
        "note": "SYNTHETIC: invented records and counts for tests. Term ids are real HPO ids; their ancestors come from the repository HPO-derived index "
        "(credit: Human Phenotype Ontology). No patient, case or publication is described.",
        "corpus_id": "SYNTH-CORPUS-0001",
        "corpus_date": "2026-12-23",
        "source": "SYNTHETIC fixture shipped with genoarch_privacy (invented records)",
        "ontology": {**onto_slice.to_dict(), "source": {"kind": "slice", "from": "genoarch-index", "ontology_version": ontology.source["ontology_version"]}},
        "records": [{"closed": closed(r["own"]), "own": sorted(r["own"]), "genes": r["genes"], "sex": r["sex"]} for r in SPECIAL],
        "groups": [{"count": g["count"], "closed": closed(g["own"]), "own": sorted(g["own"]), "genes": g["genes"], "sex": g["sex"]} for g in GROUPS],
    }


def main() -> None:
    index_path = PACKAGE.parent.parent / "web" / "data" / "index.json.gz"
    doc = build_document(index_path)
    (DATA_DIR / FIXTURE_NAME).write_text(json.dumps(doc, indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print("wrote", FIXTURE_NAME, sum(g["count"] for g in GROUPS) + len(SPECIAL), "records")


if __name__ == "__main__":
    main()
