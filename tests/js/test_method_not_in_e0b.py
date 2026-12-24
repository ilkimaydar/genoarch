"""FIX04 item 3 (CLOSE11A: three first-column rows with no E0b measurement): no number is printed for them on the page or in the documents.

The evaluation table of the Method page has a first column (the case's own paper in the index) whose intervals come from the E0b results file, which holds
14 metrics for that configuration. Three rows have no E0b measurement: the negative log-likelihood of the true disease, the gene expected calibration error and
the expected calibration error before temperature scaling. Their cells read "not measured in E0b". The stored values stay in web/data/method_card.json,
web/data/calibration.json and docs/evaluation/summary.json (the logged run); only what a reader is shown changed.
"""
# ruff: noqa: E501  (long literal strings and docstring lines; one statement per line reads better here, as in tests/core/test_modelhub_static.py)
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LABEL = "not measured in E0b"
ROWS = {
    "Negative log-likelihood of the true disease": "nll",
    "Gene expected calibration error, 15 bins": "gene_ece_15",
    "Expected calibration error before temperature scaling": "ece_15_T1",
}
CARD = json.loads((ROOT / "web" / "data" / "method_card.json").read_text(encoding="utf-8"))
CAL = json.loads((ROOT / "web" / "data" / "calibration.json").read_text(encoding="utf-8"))


def printed_rows(dom) -> dict[str, list[str]]:
    out = dom("how_to_read_flow")
    assert out["page_errors"] == []
    return {r[0]: r for r in out["metric_rows"]}


def test_the_three_rows_print_the_label_and_no_digit_in_the_first_column(dom) -> None:
    rows = printed_rows(dom)
    for label in ROWS:
        assert label in rows, label
        assert rows[label][1] == LABEL, (label, rows[label])
        assert not re.search(r"\d+\.\d+", rows[label][1]), (label, rows[label][1])  # no number, no interval
        assert rows[label][2] == "not measured", (label, rows[label])  # the second column was never measured either


def test_the_stored_values_are_not_printed_in_those_rows_or_in_the_how_to_read_sentence(dom) -> None:
    rows = printed_rows(dom)
    dc = CARD["evaluation"]["default_config"]
    for label, key in ROWS.items():
        value = f"{dc[key]:.3f}"
        assert all(value not in cell for cell in rows[label]), (label, value)
    first = dom("how_to_read_flow")["items"][0]
    assert f"{dc['gene_ece_15']:.3f}" not in first and "for the top gene it was not measured in E0b" in first


def test_the_stored_values_stay_in_the_data_files_untouched() -> None:
    for key in ROWS.values():
        card_value, cal_value = CARD["evaluation"]["default_config"][key], CAL["evaluation"]["default_config"][key]
        assert isinstance(card_value, float) and card_value == cal_value, key


def test_rows_with_an_e0b_measurement_still_print_value_and_interval(dom) -> None:
    rows = printed_rows(dom)
    for label in ("Gene top-1 accuracy", "Disease top-1 accuracy", "Disease expected calibration error, 15 bins", "AUROC of confidence for a correct top-1"):
        assert re.fullmatch(r"\d\.\d{3} \(\d\.\d{3}-\d\.\d{3}\)", rows[label][1]), (label, rows[label][1])


def _row(text: str, needle: str) -> str:
    lines = [ln for ln in text.splitlines() if needle in ln]
    assert len(lines) == 1, (needle, len(lines))
    return lines[0]


def test_the_readme_row_for_the_calibration_error_before_temperature_scaling_prints_no_number() -> None:
    row = _row((ROOT / "README.md").read_text(encoding="utf-8"), "| Expected calibration error before temperature scaling |")
    cells = [c.strip() for c in row.strip().strip("|").split("|")]
    assert cells[1] == LABEL and not re.search(r"\d+\.\d+", cells[1]) and cells[2] == "not measured", cells


def test_the_model_card_prints_neither_the_scaling_error_nor_the_default_row_nll() -> None:
    text = (ROOT / "docs" / "MODEL_CARD.md").read_text(encoding="utf-8")
    dc = CARD["evaluation"]["default_config"]
    assert not re.search(r"before temperature scaling\s+\d", text), "the prose list must not carry the value"
    default_row = _row(text, "| blended / all (default) | 0.658 | 0.818 | 0.613 | 0.764 |")
    cells = [c.strip() for c in default_row.strip().strip("|").split("|")]
    assert cells[-1] == LABEL, cells  # the NLL cell of the default configuration
    assert f"{dc['nll']:.3f}" not in default_row and f"{dc['ece_15_T1']:.3f}" not in text.split("Default configuration, further metrics", 1)[1].split("Open-world test", 1)[0]
