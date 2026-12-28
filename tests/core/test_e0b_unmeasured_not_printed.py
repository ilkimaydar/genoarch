"""FIX05 item 1 (CLOSE17 N17-03): no number is printed, in a document or in the Models page data, for the three quantities that E0b did not measure.

The E0b results file holds 14 metrics for the default configuration and no negative log-likelihood (NLL), no gene expected calibration error (ECE) and no
ECE before temperature scaling. FIX04 item 3 relabelled those cells on the Method page, in the README and in the default row of the model card; the five other
rows of the model card's NLL column still printed the logged run's values. The stored values stay in the data files (web/data/method_card.json,
web/data/calibration.json, docs/evaluation/summary.json): this test reads them to know which numbers must not appear in a document, and it never edits them.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LABEL = "not measured in E0b"
CARD = json.loads((ROOT / "web" / "data" / "method_card.json").read_text(encoding="utf-8"))
CAL = json.loads((ROOT / "web" / "data" / "calibration.json").read_text(encoding="utf-8"))
MODELS_PAGE_DATA = [ROOT / "web" / "data" / "model_hub.json", ROOT / "web" / "js" / "modelhub_data.js", ROOT / "web" / "models.html"]

# How a row or a sentence names each quantity.
NLL_NAME = re.compile(r"negative log-likelihood|\bNLL\b", re.I)
GENE_ECE_NAME = re.compile(r"gene (?:expected )?calibration error|gene ECE", re.I)
BEFORE_SCALING_NAME = re.compile(r"calibration error before (?:temperature )?scaling|ECE before (?:temperature )?scaling", re.I)
# A table row is about one of them when its first cell starts with the name ("Strict, refit 0.2478 (NLL)" is a temperature, fitted by NLL, not an NLL).
ROW_SUBJECT = [
    re.compile(r"^(?:negative log-likelihood|NLL)\b", re.I),
    re.compile(r"^gene (?:expected )?calibration error|^gene ECE", re.I),
    re.compile(r"^(?:expected )?calibration error before (?:temperature )?scaling|^ECE before (?:temperature )?scaling", re.I),
]


def documents() -> list[Path]:
    """Every Markdown document of the repository (README files, docs, packages) and the pages of the site; not the stored data files."""
    found = [ROOT / "README.md", ROOT / "CHANGELOG.md"]
    found += sorted((ROOT / "docs").rglob("*.md"))
    found += sorted((ROOT / "packages").glob("*/README.md"))
    found += sorted((ROOT / "web").glob("*.html"))
    return [p for p in found if p.is_file()]


def stored_values() -> dict[str, set[float]]:
    out: dict[str, set[float]] = {"nll": set(), "gene_ece": set(), "ece_before_scaling": set()}
    dc = CARD["evaluation"]["default_config"]
    out["nll"].add(dc["nll"])
    out["gene_ece"].add(dc["gene_ece_15"])
    out["ece_before_scaling"].add(dc["ece_15_T1"])
    for cfg in CARD["evaluation"]["all_configs"].values():
        out["nll"].add(cfg["nll"])

    def walk(node: object) -> None:  # the fit's own NLL on the calibration slice sits in the selection block of the calibration file
        if isinstance(node, dict):
            for key, value in node.items():
                if key in ("nll", "nll_cal", "nll_grid_min") and isinstance(value, float):
                    out["nll"].add(value)
                walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(CAL)
    return out


def number_forms(value: float, *, percent: bool) -> list[str]:
    forms = [f"{value:.3f}", f"{value:.4f}"]
    if percent:
        forms += [f"{value * 100:.1f}%", f"{value * 100:.1f} %"]
    return forms


def prints(line: str, form: str) -> bool:
    return re.search(r"(?<![\d.])" + re.escape(form) + r"(?!\d)", line) is not None


def table_rows(text: str) -> list[list[str]]:
    rows = []
    for line in text.splitlines():
        if line.lstrip().startswith("|"):
            rows.append([c.strip() for c in line.strip().strip("|").split("|")])
    return rows


def tables(text: str) -> list[list[list[str]]]:
    """Consecutive pipe rows form one table: header row, separator row, body rows."""
    out: list[list[list[str]]] = []
    block: list[str] = []
    for line in text.splitlines() + [""]:
        if line.lstrip().startswith("|"):
            block.append(line)
        elif block:
            out.append(table_rows("\n".join(block)))
            block = []
    return out


def test_no_stored_nll_value_is_printed_in_any_document_or_in_the_models_page_data() -> None:
    values = stored_values()["nll"]
    assert len(values) >= 12, len(values)  # six configurations plus the calibration-slice fits: the test is not vacuous
    leaks = []
    for path in documents() + MODELS_PAGE_DATA:
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for value in values:
                leaks += [(path.relative_to(ROOT).as_posix(), number, form) for form in number_forms(value, percent=False) if prints(line, form)]
    assert leaks == [], leaks


def test_no_stored_gene_ece_or_scaling_error_value_is_printed_next_to_its_name() -> None:
    values = stored_values()
    leaks = []
    for path in documents() + MODELS_PAGE_DATA:
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for name, pattern in (("gene_ece", GENE_ECE_NAME), ("ece_before_scaling", BEFORE_SCALING_NAME)):
                if not pattern.search(line):
                    continue
                forms = [form for value in values[name] for form in number_forms(value, percent=True)]
                leaks += [(path.relative_to(ROOT).as_posix(), number, name, form) for form in forms if prints(line, form)]
    assert leaks == [], leaks


def test_every_nll_column_of_a_document_table_reads_the_label_in_every_row() -> None:
    seen = 0
    for path in documents():
        for table in tables(path.read_text(encoding="utf-8")):
            header = table[0]
            for col, name in enumerate(header):
                if NLL_NAME.search(name):
                    body = [r for r in table[2:] if len(r) == len(header)]
                    assert body and all(r[col] == LABEL for r in body), (path.relative_to(ROOT).as_posix(), name, [r[col] for r in body])
                    seen += len(body)
    assert seen == 6, seen  # the model card's table of the six configurations, and no other table with an NLL column


def test_a_table_row_that_names_one_of_the_three_quantities_prints_the_label_and_no_digit() -> None:
    seen = []
    for path in documents():
        for row in table_rows(path.read_text(encoding="utf-8")):
            if any(p.search(row[0]) for p in ROW_SUBJECT):
                seen.append(path.relative_to(ROOT).as_posix())
                assert all(not re.search(r"\d", cell.replace(LABEL, "")) for cell in row[1:]), (path.relative_to(ROOT).as_posix(), row)  # "E0b" holds a digit
    assert "README.md" in seen, seen  # the README's row for the error before temperature scaling is one of them


def test_the_models_page_data_names_none_of_the_three_quantities_with_a_number() -> None:
    for path in MODELS_PAGE_DATA:
        text = path.read_text(encoding="utf-8")
        for pattern in (NLL_NAME, GENE_ECE_NAME, BEFORE_SCALING_NAME):
            for hit in pattern.finditer(text):
                assert not re.search(r"\d+\.\d+", text[hit.end(): hit.end() + 80]), (path.name, text[hit.start(): hit.end() + 80])
