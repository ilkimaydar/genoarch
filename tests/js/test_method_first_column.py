"""UX03-04 (the part INT06 left): the first column of the Method table prints its 95% interval, read from the E0b results file by script.

The first column is the value measured with the case's own paper in the index. Before, only the second column (the paper withheld) showed an interval.
`scripts/build_strict_evaluation.py` now also copies the same configuration with the paper in the index (full|all|T_original|blended/all) into
`web/data/strict_evaluation.json` (block with_own_paper); the method card carries it and the page prints `value (low-high)`.

Three levels: (1) the committed file is consistent with the method card, (2) every printed cell of the first column is recomputed from that block, and the
strict partner stands beside it, (3) with GENOARCH_E0B_RESULTS set to E0b_results.tsv (it is not in this repository) every cell is recomputed from the file.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import re
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CARD = json.loads((ROOT / "web" / "data" / "method_card.json").read_text(encoding="utf-8"))
STRICT = json.loads((ROOT / "web" / "data" / "strict_evaluation.json").read_text(encoding="utf-8"))
ROW_KEYS = {
    "Gene top-1 accuracy": "gene_top1", "Gene top-3 accuracy": "gene_top3", "Gene top-10 accuracy": "gene_top10", "Gene mean reciprocal rank": "gene_mrr",
    "Disease top-1 accuracy": "disease_top1", "Disease top-10 accuracy": "disease_top10", "Disease mean reciprocal rank": "disease_mrr",
    "Disease expected calibration error, 15 bins": "ece_15", "AUROC of confidence for a correct top-1": "auroc_conf_vs_correct",
    "Share of cases with confidence at least 0.5": "coverage_conf_ge_0.5", "Top-1 accuracy within that share": "accuracy_conf_ge_0.5",
}
NOT_IN_E0B = ["Negative log-likelihood of the true disease", "Expected calibration error before temperature scaling"]  # no interval exists for these
E0B_NAME = {"accuracy_conf_ge_0.5": "selective_accuracy_conf_ge_0.5"}
ONE_MINUS = {"coverage_conf_ge_0.5": "abstain_rate_conf_lt_0.5"}
FULL = "full|all|T_original|blended/all"
CELL = re.compile(r"^(\d\.\d{3}) \((\d\.\d{3})-(\d\.\d{3})\)$")


def printed_rows(dom) -> dict[str, list[str]]:
    out = dom("how_to_read_flow")
    assert out["page_errors"] == []
    return {r[0]: r for r in out["metric_rows"]}


def cell(est: float, lo: float, hi: float) -> str:
    return f"{est:.3f} ({lo:.3f}-{hi:.3f})"


def test_the_card_block_agrees_with_the_first_column_values_of_the_card() -> None:
    block = CARD["strict_leave_publication_out"]["with_own_paper"]
    assert block["configuration"] == FULL and block["default_config"] == STRICT["with_own_paper"]["default_config"]
    dc = CARD["evaluation"]["default_config"]
    for key in ROW_KEYS.values():
        got = block["default_config"][key]
        assert abs(got["estimate"] - dc[key]) < 5e-6, key  # the point value of the first column is the E0b estimate
        assert got["ci95"][0] <= got["estimate"] <= got["ci95"][1], key


def test_every_printed_cell_of_the_first_column_is_the_value_with_its_interval_and_the_strict_partner_stands_beside_it(dom) -> None:
    rows = printed_rows(dom)
    block = CARD["strict_leave_publication_out"]["with_own_paper"]["default_config"]
    for label, key in ROW_KEYS.items():
        est, (lo, hi) = block[key]["estimate"], block[key]["ci95"]
        assert rows[label][1] == cell(est, lo, hi), label
        assert CELL.match(rows[label][2]), (label, rows[label][2])  # the strict partner, with its own interval, in the third cell
    for label in NOT_IN_E0B:
        # FIX04 item 3: E0b has no such metric, so the cell prints no number
        assert rows[label][1] == "not measured in E0b" and rows[label][2] == "not measured", label


def test_the_headline_pair_is_printed_in_one_row_for_disease_top_one(dom) -> None:
    row = printed_rows(dom)["Disease top-1 accuracy"]
    assert row[1].startswith("0.613 (") and row[2].startswith("0.232 (")


def e0b_path() -> Path:
    value = os.environ.get("GENOARCH_E0B_RESULTS")
    if not value:
        pytest.skip("GENOARCH_E0B_RESULTS is not set (E0b_results.tsv is not in this repository)")
    return Path(value)


def test_with_the_e0b_file_every_cell_is_recomputed_from_the_file(dom) -> None:
    path = e0b_path()
    recorded = re.search(r"`E0b_results\.tsv`[^|]*\|[^|]*\| `([0-9a-f]{64})`", (ROOT / "docs" / "EVALUATION.md").read_text(encoding="utf-8")).group(1)
    assert hashlib.sha256(path.read_bytes()).hexdigest() == recorded
    with open(path, newline="", encoding="utf-8") as fh:
        by_metric = {r["metric"]: r for r in csv.DictReader(fh, delimiter="\t") if r["configuration"] == FULL}
    rows = printed_rows(dom)
    for label, key in ROW_KEYS.items():
        if key in ONE_MINUS:
            r = by_metric[ONE_MINUS[key]]
            est, lo, hi = Decimal(1) - Decimal(r["estimate"]), Decimal(1) - Decimal(r["ci95_high"]), Decimal(1) - Decimal(r["ci95_low"])
        else:
            r = by_metric[E0B_NAME.get(key, key)]
            est, lo, hi = Decimal(r["estimate"]), Decimal(r["ci95_low"]), Decimal(r["ci95_high"])
        assert rows[label][1] == cell(float(est), float(lo), float(hi)), label
