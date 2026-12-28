#!/usr/bin/env python3
"""Write web/data/strict_evaluation.json: the strict leave-publication-out values of the default configuration, with their intervals.

Usage: python scripts/build_strict_evaluation.py --e0b PATH/E0b_results.tsv [--out web/data/strict_evaluation.json] [--check]

The E0b files are not in this repository (docs/EVALUATION.md, section "Reproducing"). This script reads one of them, E0b_results.tsv, and
refuses it unless its SHA-256 equals the checksum that docs/EVALUATION.md records for that file. It copies the rows of one configuration (the
default: blended, all sources, reported temperature, case's own paper withheld) under the key names of the method card's
evaluation.default_config, so that every headline key there has a strict partner of the same name. Every number comes from the file; none is
typed here. The share of cases answered is derived as one minus the abstain rate, with the two interval ends swapped (percentile intervals).

--check exits 1 when the committed output differs from what the file produces; nothing is written then.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVALUATION = ROOT / "docs" / "EVALUATION.md"
OUT = ROOT / "web" / "data" / "strict_evaluation.json"

CONFIGURATION = "strict|all|T_original|blended/all"
# the same engine configuration with the case's own paper in the index (the first column of the Method table)
FULL_CONFIGURATION = "full|all|T_original|blended/all"
# method-card key -> E0b metric name (the same name unless listed)
CARD_KEYS = ["disease_top1", "disease_top3", "disease_top10", "disease_mrr", "gene_top1", "gene_top3", "gene_top10", "gene_mrr",
             "ece_15", "mean_top1_confidence", "auroc_conf_vs_correct", "coverage_conf_ge_0.5", "accuracy_conf_ge_0.5"]
E0B_NAME = {"accuracy_conf_ge_0.5": "selective_accuracy_conf_ge_0.5"}
ONE_MINUS = {"coverage_conf_ge_0.5": "abstain_rate_conf_lt_0.5"}

LABEL = "Strict leave-publication-out: the case's own source paper is withheld from the evidence (experiment E0b)."
PAIRS_WITH = ("evaluation.default_config of the method card: measured with the case's own paper in the index, "
              "inflated by source-publication overlap")
STATUS = ("Internal re-evaluation of 23 December 2026, run by AI agents; not peer reviewed; no person has reproduced it. "
          "The files behind it are not in this repository.")


def recorded_checksum(text: str) -> str:
    m = re.search(r"`E0b_results\.tsv`[^|]*\|[^|]*\| `([0-9a-f]{64})`", text)
    if not m:
        raise SystemExit("docs/EVALUATION.md records no checksum for E0b_results.tsv")
    return m.group(1)


def read_rows(path: Path, configuration: str) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as fh:
        rows = [r for r in csv.DictReader(fh, delimiter="\t") if r["configuration"] == configuration]
    if not rows:
        raise SystemExit(f"{path}: no rows for configuration {configuration!r}")
    return rows


def values_for(e0b: Path, configuration: str) -> tuple[dict[str, dict], dict]:
    """The 13 card keys of one configuration, each as {estimate, ci95}; the second item is the file's disease_top1 row (case counts)."""
    by_metric = {r["metric"]: r for r in read_rows(e0b, configuration)}
    values: dict[str, dict] = {}
    for key in CARD_KEYS:
        if key in ONE_MINUS:
            r = by_metric[ONE_MINUS[key]]
            one = Decimal(1)
            est, lo, hi = one - Decimal(r["estimate"]), one - Decimal(r["ci95_high"]), one - Decimal(r["ci95_low"])
        else:
            r = by_metric[E0B_NAME.get(key, key)]
            est, lo, hi = Decimal(r["estimate"]), Decimal(r["ci95_low"]), Decimal(r["ci95_high"])
        values[key] = {"estimate": float(est), "ci95": [float(lo), float(hi)]}
    return values, by_metric["disease_top1"]


def build(e0b: Path, evaluation_text: str, configuration: str = CONFIGURATION) -> dict:
    data = e0b.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != recorded_checksum(evaluation_text):
        raise SystemExit(f"{e0b}: SHA-256 {digest} differs from the checksum recorded in docs/EVALUATION.md")
    values, first = values_for(e0b, configuration)
    own_values, own_first = values_for(e0b, FULL_CONFIGURATION)
    assert (own_first["n_cases"], own_first["n_diseases"], own_first["interval_type"]) == (first["n_cases"], first["n_diseases"], first["interval_type"])
    return {
        "format": "genoarch-strict-evaluation",
        "version": 1,
        "label": LABEL,
        "pairs_with": PAIRS_WITH,
        "status": STATUS,
        "source": {
            "file": "E0b_results.tsv", "sha256": digest, "bytes": len(data), "configuration": configuration,
            "slice": "test", "n_cases": int(first["n_cases"]), "n_cases_with_gene_in_index": int(first["n_gene_cases"]),
            "n_diseases": int(first["n_diseases"]), "interval": first["interval_type"], "documented_in": "docs/EVALUATION.md",
        },
        "default_config": values,
        "with_own_paper": {
            "label": ("Same file and slice, with the case's own source paper in the index (the first column of the Method table). "
                      "Intervals are 95% cluster-bootstrap percentile intervals."),
            "configuration": FULL_CONFIGURATION,
            "default_config": own_values,
        },
        "derived": {k: f"one minus {v}; the two interval ends are swapped" for k, v in ONE_MINUS.items()},
    }


def render(doc: dict) -> str:
    return json.dumps(doc, indent=1, ensure_ascii=False) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--e0b", required=True, help="path to E0b_results.tsv (outside this repository)")
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--check", action="store_true", help="exit 1 if the output file differs from what the E0b file produces")
    args = ap.parse_args()
    text = render(build(Path(args.e0b), EVALUATION.read_text(encoding="utf-8")))
    out = Path(args.out)
    if args.check:
        if not out.exists() or out.read_text(encoding="utf-8") != text:
            print(f"{out}: differs from what {args.e0b} produces", file=sys.stderr)
            return 1
        return 0
    out.write_text(text, encoding="utf-8")
    print(f"{out}: written from {args.e0b}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
