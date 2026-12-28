"""UX03-04 guard: the Method page's Correction lead, its run date and the strict answered-share interval agree with docs/EVALUATION.md.

Added by INT06 after CLOSE03 found that no test read these sentences (a later trim could undo them).

On the numbers: CLOSE03 read 0.2068 and 0.793 from the first strict abstain row of E0b_results.tsv, which is the asymmetric/omim
configuration. The table in docs/EVALUATION.md, the Method page and the repository default are the blended configuration with all
sources (T 0.1736). Its strict row gives abstain 0.750966 (0.706216-0.793649), so the answered share is 0.249034 (0.206351-0.293784) and
the printed values 0.249 (0.206-0.294) and 0.706-0.794 are right. This file ties the places to one rule (answered = 1 - abstain, the two
interval ends swapped) and, when GENOARCH_E0B_RESULTS names the E0b file (it is not in this repository), recomputes every cell of the
strict row from that file and shows that the asymmetric/omim row does not reproduce the table.
"""
from __future__ import annotations

import csv
import hashlib
import os
import re
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
EVALUATION = ROOT / "docs" / "EVALUATION.md"
APP = ROOT / "web" / "js" / "app.js"
CELL = re.compile(r"(\d\.\d{3}) \((\d\.\d{3})-(\d\.\d{3})\)")
DEFAULT_CONFIGURATION = "strict|all|T_original|blended/all"
OTHER_CONFIGURATION = "strict|all|T_original|asymmetric/omim"  # the row CLOSE03 read

LEAD_PHRASES = (
    "<strong>Correction (December 2026).</strong>",
    "inflated by source-publication overlap",
    "5,346 of the 6,726 test cases (79.5%)",
    "withholds it (strict leave-publication-out)",
    "an internal re-evaluation run on 23 December 2026 that has not been peer reviewed",
    "the files behind it are not in this repository",
    "Neither column is a measurement on undiagnosed patients",
)


def app_text() -> str:
    return APP.read_text(encoding="utf-8")


def evaluation_text() -> str:
    return EVALUATION.read_text(encoding="utf-8")


def lpo_values(source: str) -> dict[str, str]:
    block = re.search(r"const LPO = \{(.*?)\n  \};", source, re.S)
    assert block, "app.js no longer holds the LPO block"
    return dict(re.findall(r'(\w+): "([^"]+)"', block.group(1)))


def strict_row_cells(text: str) -> list[str]:
    """Abstain, accuracy when answering, AUROC and ECE of the strict, reported-temperature row of the abstention table."""
    line = next(ln for ln in text.splitlines() if ln.startswith("| Strict, 0.1736 |"))
    return [c.strip() for c in line.strip().strip("|").split("|")][1:]


def complement(cell: str) -> str:
    """'0.751 (0.706-0.794)' -> '0.249 (0.206-0.294)': one minus each number, the two interval ends swapped (percentile intervals)."""
    m = CELL.fullmatch(cell)
    assert m, cell
    est, lo, hi = (Decimal(x) for x in m.groups())
    one = Decimal(1)
    return f"{one - est} ({one - hi}-{one - lo})"


def lead_problems(source: str) -> list[str]:
    start = source.find("<strong>Correction (December 2026).</strong>")
    lead = source[start:source.find("</p>", start)] if start >= 0 else ""
    return [p for p in LEAD_PHRASES if p not in lead]


# ----------------------------------------------------------------------------------------------- the lead and its date
def test_the_correction_lead_keeps_its_sentences_and_date() -> None:
    assert lead_problems(app_text()) == []
    # the date on the page is the date the evaluation document carries
    assert re.search(r"^Prepared 2026-12-23 from two internal analyses", evaluation_text(), re.M)
    assert "23 December 2026" in app_text().split("Strict leave-publication-out removes")[1]  # and the strict paragraph repeats it


def test_the_lead_check_fails_when_a_sentence_or_the_date_is_dropped() -> None:
    src = app_text()
    assert lead_problems(src.replace("run on 23 December 2026", "run in December 2026")) != []
    assert lead_problems(src.replace("the files behind it are not in this repository", "")) != []
    assert lead_problems(src.replace("<strong>Correction (December 2026).</strong>", "<strong>Note.</strong>")) != []


# ----------------------------------------------------------------------------------------------- the intervals
def test_the_strict_answered_share_is_one_minus_the_strict_abstain_row() -> None:
    text, lpo = evaluation_text(), lpo_values(app_text())
    abstain = strict_row_cells(text)[0]
    assert complement(abstain) == lpo["coverage"], (abstain, lpo["coverage"])
    # the sentence under the table states the same three numbers
    assert f"The strict share of cases answered, {lpo['coverage']}, is one minus the strict abstain rate" in text
    est, lo, hi = CELL.fullmatch(abstain).groups()
    assert f"({est}, interval {lo}-{hi})" in text


def test_the_page_values_equal_the_strict_row_and_the_strict_pair_table() -> None:
    text, lpo = evaluation_text(), lpo_values(app_text())
    _, accuracy, auroc, ece = strict_row_cells(text)
    assert (lpo["accuracy_answered"], lpo["auroc"], lpo["ece_15"]) == (accuracy, auroc, ece)
    pair = {c: ln for c in ("Strict leave-publication-out, case's own paper withheld",) for ln in text.splitlines() if ln.startswith(f"| {c}")}
    cells = [x.strip() for x in next(iter(pair.values())).strip().strip("|").split("|")]
    assert (lpo["disease_top1"], lpo["gene_top1"]) == (cells[1], cells[2])


def test_the_complement_rule_fails_on_a_changed_end() -> None:
    assert complement("0.751 (0.706-0.794)") == "0.249 (0.206-0.294)"
    assert complement("0.751 (0.706-0.794)") != "0.249 (0.207-0.294)"  # one end moved by 0.001
    assert complement("0.751 (0.706-0.793)") == "0.249 (0.207-0.294)"  # consistent, but only for a different abstain row


# ----------------------------------------------------------------------------------------------- the E0b file (outside the repository)
E0B = os.environ.get("GENOARCH_E0B_RESULTS", "")


def e0b_rows(configuration: str) -> dict[str, tuple[float, float, float]]:
    with open(E0B, newline="", encoding="utf-8") as fh:
        rows = csv.DictReader(fh, delimiter="\t")
        return {r["metric"]: (float(r["estimate"]), float(r["ci95_low"]), float(r["ci95_high"])) for r in rows if r["configuration"] == configuration}


def cell(est: float, lo: float, hi: float) -> str:
    return f"{est:.3f} ({lo:.3f}-{hi:.3f})"


@pytest.mark.skipif(not E0B or not Path(E0B).is_file(), reason="GENOARCH_E0B_RESULTS is not set: the E0b files are not in this repository")
def test_the_strict_row_is_recomputed_from_the_e0b_file() -> None:
    text = evaluation_text()
    recorded = re.search(r"`E0b_results\.tsv`[^|]*\|[^|]*\| `([0-9a-f]{64})`", text).group(1)
    assert hashlib.sha256(Path(E0B).read_bytes()).hexdigest() == recorded
    abstain, accuracy, auroc, ece = strict_row_cells(text)
    rows = e0b_rows(DEFAULT_CONFIGURATION)
    assert cell(*rows["abstain_rate_conf_lt_0.5"]) == abstain
    assert cell(*rows["selective_accuracy_conf_ge_0.5"]) == accuracy
    assert cell(*rows["auroc_conf_vs_correct"]) == auroc and cell(*rows["ece_15"]) == ece
    est, lo, hi = rows["abstain_rate_conf_lt_0.5"]
    assert cell(1 - est, 1 - hi, 1 - lo) == lpo_values(app_text())["coverage"]
    # the row CLOSE03 read is another configuration: its accuracy cell does not reproduce the table
    other = e0b_rows(OTHER_CONFIGURATION)
    assert cell(*other["selective_accuracy_conf_ge_0.5"]) != accuracy
