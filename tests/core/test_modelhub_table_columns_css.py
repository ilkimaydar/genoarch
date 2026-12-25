"""FIX04 item 5 (UX04-05, CLOSE11B N1): the Models tables keep every column at least 60 px wide and no longer break words into single letters.

At 320 px five of 18 tables had a column under 45 px (Gate state, Status, Engine: the nine-letter word SECONDARY filled five lines in a 39 px cell), because
`overflow-wrap: anywhere` let the automatic table layout shrink a column below its longest word. These tests read web/css/modelhub.css; the measuring test in a
real browser is tests/browser/test_models_table_columns.py (opt-in). The older DOM test that reads the 40rem minimum width of the table stays.
"""
# ruff: noqa: E501  (long literal strings and docstring lines; one statement per line reads better here, as in tests/core/test_modelhub_static.py)
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CSS = (ROOT / "web" / "css" / "modelhub.css").read_text(encoding="utf-8")
CSS_NO_COMMENTS = re.sub(r"/\*.*?\*/", " ", CSS, flags=re.S)


def declarations(selector: str) -> list[dict[str, str]]:
    """Every rule whose selector list is exactly ``selector``, as a property dict."""
    found = []
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", CSS_NO_COMMENTS):
        if " ".join(sel.split()) == selector:
            found.append({k.strip(): v.strip() for k, v in re.findall(r"([a-z-]+)\s*:\s*([^;]+);?", body)})
    return found


def rem(value: str) -> float:
    m = re.fullmatch(r"([0-9.]+)rem", value.strip())
    assert m, value
    return float(m.group(1))


def test_every_cell_has_a_minimum_width_of_at_least_60_px_counted_at_16_px_text():
    rules = declarations(".mh-table th, .mh-table td")
    assert len(rules) == 1, rules
    assert rem(rules[0]["min-width"]) * 16 >= 60
    assert rules[0]["box-sizing"] == "border-box", "the minimum counts the padding, so the column is at least that wide"


def test_prose_cells_break_a_word_only_when_nothing_else_fits_and_never_shrink_below_it():
    rules = declarations(".mh-table th, .mh-table td")
    assert rules[0]["overflow-wrap"] == "break-word", "anywhere lets the table layout shrink a column below its longest word"
    assert "overflow-wrap: anywhere" not in re.sub(r"\.mh-(?:table (?:td|th)\.mh-src[^{]*|mono)\s*\{[^}]*\}", "", CSS_NO_COMMENTS).split(".mh-table th, .mh-table td", 1)[1].split(".mh-table thead", 1)[0]


def test_the_source_file_column_keeps_anywhere_because_a_path_has_no_space():
    rules = declarations(".mh-table td.mh-src, .mh-table th.mh-src")
    assert rules and rules[0]["overflow-wrap"] == "anywhere"


def test_the_scroll_region_and_the_table_minimum_stay():
    assert declarations(".mh-scroll")[0]["overflow-x"] == "auto"
    assert rem(declarations(".mh-table")[-1]["min-width"]) >= 36  # the rule the DOM test reads
    row_header = declarations(".mh-table tbody th")
    assert rem(row_header[0]["min-width"]) >= 9
