"""A headline accuracy never appears on a page without its strict partner (decision D-130; kept after the public-main merge, INT04).

The headline values (disease top-1 0.613, gene top-1 0.658) were measured with the case's own source paper in the index and are inflated
by source-publication overlap. The partner values (disease top-1 0.232, gene top-1 0.305) withhold that paper. Two checks:

1. Text pages. Every public text file that holds a headline value also holds its own partner within a window of characters (a table row,
   the paragraph around it, or the caption of the table below it): disease 0.613 or 61.3% needs 0.232 or 23.2%; gene 0.658 or 65.8% needs
   0.305 or 30.5%.
2. The Method page is built in web/js/app.js from data/method_card.json, so its headline values are not in the source text. Every row of the
   evaluation table that shows an accuracy, calibration or abstention value from the method card must pass a fourth argument, the
   withheld value; only the rows that were not measured with the paper withheld (negative log-likelihood, calibration error before
   temperature scaling) may go without.

Each check has a negative control built from a sample, so the test would fail on a page that lost its partner. Nothing here reads the network.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
WINDOW = 900  # characters either side; the farthest pair in the tree today is 732 apart (the full-index table and the withheld table below it)

HEADLINE_AND_PARTNER = {
    "disease top-1": (re.compile(r"(?<![\d.])(?:0\.613|61\.3 ?%)(?!\d)"), re.compile(r"(?<![\d.])(?:0\.232|23\.2 ?%)(?!\d)")),
    "gene top-1": (re.compile(r"(?<![\d.])(?:0\.658|65\.8 ?%)(?!\d)"), re.compile(r"(?<![\d.])(?:0\.305|30\.5 ?%)(?!\d)")),
}
# Values the Method page shows next to the stored method-card value. Rows without a withheld value are listed by name.
NOT_MEASURED_WITHHELD = {"nll", "ece_15_T1"}
PUBLIC_TEXT_SUFFIXES = {".md", ".html", ".js"}


def is_own_git_work_tree(root: Path = ROOT) -> bool:
    """True when ``root`` is the top folder of a git work tree. A plain ``git archive`` export, or a folder inside some other repository, is not."""
    try:
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=root, capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return False
    return bool(top) and Path(top).resolve() == root.resolve()


NOT_A_WORK_TREE = "this folder is not a git work tree (a plain git archive export has no .git), and this test lists the files git tracks"


def tracked_files() -> list[str]:
    """The files git tracks. Inside a work tree a failure of ``git ls-files`` is an error, never a quiet empty list."""
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    return [line for line in out.splitlines() if line]


def public_text_files() -> list[str]:
    """Top-level notes, documents, the website scripts and pages, the method card, its generator and the package readmes."""
    chosen = []
    for name in tracked_files():
        path = Path(name)
        top = path.parts[0]
        if name in {"web/data/method_card.json", "core/genoarch_core/method_card.py"}:
            chosen.append(name)
        elif path.suffix in PUBLIC_TEXT_SUFFIXES and (
            len(path.parts) == 1 or top in {"docs", "web"} or (top == "packages" and path.name == "README.md")
        ):
            chosen.append(name)
    return chosen


def headline_without_partner(text: str, window: int = WINDOW) -> list[str]:
    """Names of the headline values in the text that have no partner of their own kind within ``window`` characters."""
    missing = []
    for kind, (headline, partner) in HEADLINE_AND_PARTNER.items():
        partners = [match.start() for match in partner.finditer(text)]
        for match in headline.finditer(text):
            if not any(abs(match.start() - other) <= window for other in partners):
                missing.append(f"{kind} {match.group(0)} at line {text[:match.start()].count(chr(10)) + 1}")
    return missing


def metric_calls(source: str) -> list[tuple[str, list[str]]]:
    """Every ``metric(label, value, fmt[, withheld])`` call in the source with its top-level arguments (the label first)."""
    calls = []
    for start in (m.end() for m in re.finditer(r"\bmetric\(", source)):
        depth, quote, args, current, i = 1, None, [], [], start
        while i < len(source) and depth:
            ch = source[i]
            if quote:
                current.append(ch)
                if ch == "\\":
                    i += 1
                    current.append(source[i])
                elif ch == quote:
                    quote = None
            elif ch in "\"'`":
                quote = ch
                current.append(ch)
            elif ch in "([{":
                depth += 1
                current.append(ch)
            elif ch in ")]}":
                depth -= 1
                if depth:
                    current.append(ch)
            elif ch == "," and depth == 1:
                args.append("".join(current).strip())
                current = []
            else:
                current.append(ch)
            i += 1
        args.append("".join(current).strip())
        if len(args) >= 3 and args[1].startswith("dc"):
            calls.append((args[1], args))
    return calls


def rows_without_withheld_value(source: str) -> list[str]:
    bad = []
    for value, args in metric_calls(source):
        key = re.sub(r"^dc(?:\.|\[\")", "", value).rstrip("\"]")
        if key in NOT_MEASURED_WITHHELD:
            continue
        if len(args) < 4 or args[3] in {"", "undefined", "null"}:
            bad.append(f"{args[0]} ({key})")
    return bad


def test_every_public_text_that_holds_a_headline_value_holds_its_strict_partner_beside_it():
    if not is_own_git_work_tree():
        pytest.skip(NOT_A_WORK_TREE)
    files = public_text_files()
    assert "README.md" in files and "docs/MODEL_CARD.md" in files and "web/index.html" in files and "web/js/app.js" in files
    holding = []
    failures = []
    for name in files:
        text = (ROOT / name).read_text(encoding="utf-8")
        if any(headline.search(text) for headline, _ in HEADLINE_AND_PARTNER.values()):
            holding.append(name)
        failures += [f"{name}: {item}" for item in headline_without_partner(text)]
    # the files that matter are among those that hold a headline; this guards against a scan that silently covers nothing
    for expected in ("README.md", "docs/MODEL_CARD.md", "docs/DATA_CARD.md", "docs/EVALUATION.md", "web/index.html", "web/data/method_card.json"):
        if expected == "docs/DATA_CARD.md":
            continue  # holds the overlap counts, not the accuracy values
        assert expected in holding, f"{expected} no longer holds a headline value, so the scan would not see it"
    assert failures == [], "headline value without its strict partner: " + "; ".join(failures)


def test_the_partner_check_fails_on_a_page_that_lost_its_partner():
    paired = "Disease top-1 0.613 (reported); with the paper withheld 0.232. Gene top-1 0.658; withheld 0.305."
    assert headline_without_partner(paired) == []
    assert len(headline_without_partner("Disease top-1 is 0.613 on the test slice.")) == 1
    assert len(headline_without_partner("Disease top-1 61.3% and gene top-1 65.8%.")) == 2
    # the disease partner does not stand in for the gene headline, and a partner outside the window does not count
    assert len(headline_without_partner("Gene top-1 0.658; disease top-1 withheld 0.232.")) == 1
    assert len(headline_without_partner("Disease top-1 0.613." + " " * 2000 + "withheld 0.232")) == 1
    # a number that only starts like a headline is not one
    assert headline_without_partner("0.6135 and 10.613 and 0.6581") == []


def test_every_method_page_row_with_a_method_card_value_has_a_withheld_value():
    source = (ROOT / "web" / "js" / "app.js").read_text(encoding="utf-8")
    calls = metric_calls(source)
    keys = {re.sub(r"^dc(?:\.|\[\")", "", value).rstrip("\"]") for value, _ in calls}
    # the accuracy rows exist (a refactor that renames the helper would otherwise make this test vacuous)
    assert {"gene_top1", "disease_top1", "gene_top10", "disease_top10", "ece_15", "auroc_conf_vs_correct"} <= keys
    assert rows_without_withheld_value(source) == []
    # the rows without a withheld value are exactly the ones named above
    assert {key for key in keys if key in NOT_MEASURED_WITHHELD} == NOT_MEASURED_WITHHELD


def test_the_row_check_fails_on_a_row_that_lost_its_withheld_value():
    ok = 'metric("Disease top-1 accuracy", dc.disease_top1, f3, LPO.disease_top1)'
    assert rows_without_withheld_value(ok) == []
    assert rows_without_withheld_value('metric("Disease top-1 accuracy", dc.disease_top1, f3)') == ['"Disease top-1 accuracy" (disease_top1)']
    assert rows_without_withheld_value('metric("Gene top-1", dc.gene_top1, f3, undefined)') == ['"Gene top-1" (gene_top1)']
    # a bracketed key with commas inside a template string does not confuse the argument split
    tricky = 'metric("Share, at least 0.5", dc["coverage_conf_ge_0.5"], f3, LPO.coverage)'
    assert rows_without_withheld_value(tricky) == []
    assert rows_without_withheld_value(tricky.replace(", LPO.coverage", "")) == ['"Share, at least 0.5" (coverage_conf_ge_0.5)']
    assert rows_without_withheld_value('metric("NLL", dc.nll, f3)') == []


@pytest.mark.parametrize("name", ["README.md", "docs/MODEL_CARD.md", "web/index.html"])
def test_the_pages_say_the_headline_is_inflated_where_they_show_it(name):
    text = (ROOT / name).read_text(encoding="utf-8")
    flat = re.sub(r"\s+", " ", text).lower()
    assert "inflated" in flat, name


HEADLINE_TABLE_FIRST_CELL = "Configuration (case's own paper in the index)"
OLD_HEADLINE_TABLE_HEADER = "| Configuration | Gene top-1 | Gene top-10 | Disease top-1 | Disease top-10 | ECE | NLL |"


def headline_table_first_header_cell(text: str) -> str:
    """The first header cell of the table that holds the headline row of the model card (the row of the default configuration with the gene top-1 0.658)."""
    lines = text.splitlines()
    row = next(i for i, line in enumerate(lines) if line.startswith("| blended / all (default) | 0.658 |"))
    header = next(lines[i] for i in range(row, -1, -1) if lines[i].startswith("| Configuration"))
    return header.split("|")[1].strip()


def test_the_model_card_table_with_the_headline_row_carries_its_label_in_its_first_header_cell():
    """VER34D-013 (VER33H-003): the label that says the case's own paper is in the index stands in the table's own header cell, not only above it."""
    text = (ROOT / "docs" / "MODEL_CARD.md").read_text(encoding="utf-8")
    assert headline_table_first_header_cell(text) == HEADLINE_TABLE_FIRST_CELL
    assert OLD_HEADLINE_TABLE_HEADER not in text


def test_the_header_check_fails_on_the_old_header_cell():
    """Negative control on the card itself: the old first cell put back in the same text is read as Configuration alone."""
    text = (ROOT / "docs" / "MODEL_CARD.md").read_text(encoding="utf-8")
    labelled_cell = "| " + HEADLINE_TABLE_FIRST_CELL + " |"
    assert labelled_cell in text
    with_old_cell = text.replace(labelled_cell, "| Configuration |", 1)
    assert headline_table_first_header_cell(with_old_cell) == "Configuration" != HEADLINE_TABLE_FIRST_CELL
