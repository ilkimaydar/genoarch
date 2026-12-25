"""The worked example: three of the tasks run on the SYNTHETIC inputs in `examples/` and print one JSON document (kept byte for byte in `examples/golden/`).

Gene overlap and the last-exon NMD reading (S20-06), the repeat module with the phenotype gate (S20-13) and the corpus build with its pin (SX3-03).
Nothing here opens a connection,
reads a clock or a random source; every output carries the `DEFAULT_ASSUMED` label rows of the decisions it was built under.
"""

from __future__ import annotations

import json
from typing import Any

from genoarch_casebook import IcTable

from .constants import LABEL, RUO_NOTICE, SYNTHETIC_NOTICE
from .corpus_store import build_corpus
from .fixtures import GOLDEN_DIR, read_json, read_text
from .gene_models import overlap_report, read_gene_models
from .repeats import assess_repeats, load_loci, parse_repeat_calls

REGION = ("3", 1000000, 1180000, "DEL")  # the 180 kb loss of the S20 worked example (invented coordinates)
CASE_HPO = ["HP:0001250"]  # the example's phenotype term (as in the S20 worked example)
GOLDEN_NAME = "worked_example.json"


def run() -> dict[str, Any]:
    """Build the example output from the files in `examples/`."""
    genes = read_gene_models(read_text("mane_like_genes.synthetic.tsv"), resource_id="synthetic_mane_like")
    overlap = overlap_report(genes.table, *REGION)
    calls, dropped = parse_repeat_calls(read_json("repeat_calls.synthetic.json"))
    repeats = assess_repeats(calls, load_loci(read_json("repeat_catalogue.synthetic.json")), CASE_HPO)
    store = read_json("store_cases.synthetic.json")
    build = build_corpus(store, ontology=IcTable(store["ontology"]), floor=store["floor"])
    return {
        "synthetic_notice": SYNTHETIC_NOTICE,
        "label": LABEL,
        "notice": RUO_NOTICE,
        "gene_overlap": {
            "region": list(REGION),
            "genes": [{"symbol": g["symbol"], "part": g["part"], "nmd": g["nmd"]["status"]} for g in overlap["genes"]],
            "protein_coding_count": overlap["protein_coding_count"],
            "section3_points": overlap["section3_points"],
            "skipped_non_select_rows": genes.skipped_non_select,
            "default_assumed": list(genes.default_assumed),
        },
        "repeats": {**repeats, "dropped_calls": dropped},
        "corpus": {
            "pin": build.pin.model_dump(mode="json"),
            "n_cases": build.report.n_cases,
            "n_without_usable_term": build.report.n_without_usable_term,
            "n_terms_dropped": build.report.n_terms_dropped,
            "excluded_features_dropped": build.store.n_excluded_features,
            "fields_dropped": build.store.dropped_fields,
            "placement": build.placement,
            "default_assumed": list(build.default_assumed),
        },
    }


def render(output: dict[str, Any]) -> str:
    """The text form of the output: sorted keys, two-space indent, one trailing newline (byte-stable)."""
    return json.dumps(output, indent=2, sort_keys=True, ensure_ascii=True) + "\n"


def golden_text() -> str:
    """The stored golden output."""
    return (GOLDEN_DIR / GOLDEN_NAME).read_text(encoding="utf-8")


def main() -> int:
    """Print the example output (`python -m genoarch_svcnv_ext`)."""
    print(render(run()), end="")
    return 0
