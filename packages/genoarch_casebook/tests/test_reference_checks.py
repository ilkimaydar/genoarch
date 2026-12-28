"""Equivalents of the reference checks of the SX3 examples (`sx3_checks.py`: C1 to C9, F1 to F13, I1 to I12, X1 to X9),
named by check id.

The reference script is not imported or run here; each test restates the check on this package's own code. F11 (ledger codes against the SI1 register)
is not built: the register was not read.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest
from genoarch_casebook import (
    TEMPLATES,
    PlainCard,
    S5cQuery,
    count_entries,
    csv_text,
    lint_families,
    lookup,
    reading_gate,
    render_limits_view,
    score,
)
from genoarch_casebook.worked_example import KNOWLEDGE_ASOF, build_8i, load_5c, load_17f, read_json, run_5c, run_17f
from pydantic import ValidationError

from .helpers import PACKAGE_DIR, SPEC_DIR_VARIABLE, TEST_GOLDEN

SPEC_FILE = "SX3 - Case lookup, limits view and hypothesis ledger 5c 17f 8i.md"


def test_c1_one_pair_score_is_worked_by_hand():
    index, ontology, _, queries = load_5c()
    terms = next(item for item in queries if item["query_id"] == "Q-A")["terms"]
    case = next(item for item in index.cases if item.case_id == "SYN-CASE-01")
    by_hand = 0.5 * ((2.1 + 3.6 + 2.2 + 0.0) / 4 + (2.1 + 3.6 + 2.2) / 3)  # worked on paper from the example's information-content values
    assert abs(score(ontology, sorted(terms), sorted(case.terms)) - by_hand) < 1e-9 and abs(by_hand - 2.30417) < 1e-5


def test_c3_rows_are_ranked_at_most_ten_and_at_or_above_the_floor_of_the_stratum():
    index, _, _, _ = load_5c()
    for output in run_5c():
        scores = [row["score"] for row in output["rows"]]
        assert scores == sorted(scores, reverse=True) and len(scores) <= 10
        assert all(value >= output["floor"] for value in scores)
        if output["rows"]:
            assert output["floor"] == index.floor[output["stratum"]]


def test_c4_masking_removes_the_identical_profile_case_that_would_rank_first():
    index, ontology, ic_pin, queries = load_5c()
    raw = next(item for item in queries if item["query_id"] == "Q-A")
    query = S5cQuery(query_id="Q-A", hpo_present=raw["terms"], s01_1d_status="ANSWERED", own_publications=raw["own_publications"], corpus_pin=index.pin())
    unmasked = lookup(query, index, ontology, knowledge_asof=KNOWLEDGE_ASOF, ic_pin=ic_pin, masking=False)
    masked = lookup(query, index, ontology, knowledge_asof=KNOWLEDGE_ASOF, ic_pin=ic_pin)
    assert unmasked["rows"][0]["flags"] == ["identical_profile"] and unmasked["rows"][0]["source"]["id"] in raw["own_publications"]
    assert all(row["flags"] == [] for row in masked["rows"]) and masked["rows"][0]["source"]["id"] not in raw["own_publications"]


def test_c5_header_row_sources_and_no_count_of_patients_phrase():
    for output in run_5c():
        if output["status"] != "ANSWERED":
            continue
        assert output["header"].startswith("Published cases only")
        assert all(row["source"]["id"] and row["corpus_release"] for row in output["rows"])
        assert not re.search(r"\d+\s+(similar\s+)?patients", repr(output))


def test_c6_no_rows_after_an_abstention_and_the_short_list_statement_only_for_one_or_two_rows():
    for output in run_5c():
        if output["status"] == "ABSTAINED":
            assert output["rows"] == [] and output["header"] is None and output["few_rows_note"] is None
        else:
            assert (output["few_rows_note"] is not None) == (len(output["rows"]) < 3)


def test_f4_f6_f7_f12_the_built_page_is_clean_short_readable_and_complete():
    inp = load_17f()
    view = run_17f()["view"]["view"]
    assert lint_families(view["text"]) == []  # F4
    gate = reading_gate(view["text"], inp.cards)
    assert gate["passed"] and view["fk_grade"] <= 9.0 and view["words"] <= 600  # F6: the page and each card at grade 9 or below, one page
    assert inp.templates.strings.no_rec in view["text"] and inp.templates.ruo_notice == view["footer"]["text"]  # F7
    for card in inp.cards:  # F12: the five plain fields and an A10 reason
        assert set(PlainCard.model_fields) == {"headline", "what_happened", "not_meaning", "what_would_change_it", "read_more"} and card.a10_reason
    with pytest.raises(ValidationError):
        PlainCard.model_validate({"headline": "x", "what_happened": "y", "not_meaning": "z", "what_would_change_it": "w"})  # read_more is missing
    assert render_limits_view(inp)["view"]["text"] == view["text"]


def test_i5_i9_the_summary_parts_add_up_and_the_csv_holds_no_case_reference_or_date():
    ledger = build_8i()
    counts = count_entries(ledger.entries)
    assert counts["n_with_prospective_outcome"] + counts["n_pre_asof_only"] + counts["n_not_reported"] == counts["n_active_hypotheses"] == 19  # I5
    text = csv_text(counts)
    assert "cr_" not in text and not re.search(r"\d{4}-\d{2}-\d{2}", text) and "<5" in text  # I9


def strings_of(tree):
    if isinstance(tree, str):
        yield tree
    elif isinstance(tree, dict):
        for value in tree.values():
            yield from strings_of(value)
    elif isinstance(tree, list):
        for item in tree:
            yield from strings_of(item)


def test_x2_x3_no_url_proxy_or_dosing_word_in_any_example_or_golden_file():
    for path in sorted((PACKAGE_DIR / "examples").rglob("*.json")):
        for text in strings_of(read_json(path)):
            assert not re.search(r"https?://|www\.|proxy", text, flags=re.I), path.name
            assert "dosing" not in lint_families(text), path.name  # X3: no dosing words (the stand-in lint's dosing family)
    assert not re.search(r"https?://", (PACKAGE_DIR / "README.md").read_text(encoding="utf-8"))


def section5_rows(text: str):
    rows = {}
    for line in text.splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if line.startswith("|`") and len(cells) == 7:
            rows[cells[0].strip("`")] = {
                "row": cells[1],
                "detail": cells[3],
                "next_action": cells[4],
                "resolves_with": cells[5].strip("`"),
                "a10": cells[6].strip("`"),
            }
    return rows


def test_x4_the_section_5_table_of_the_specification_equals_the_abstention_templates():
    copied = section5_rows((TEST_GOLDEN / "spec" / "section5_table.md").read_text(encoding="utf-8"))
    assert list(copied) == list(TEMPLATES) and len(copied) == 8
    for reason, template in TEMPLATES.items():
        assert copied[reason] == {
            "row": template.row,
            "detail": template.detail,
            "next_action": template.next_action,
            "resolves_with": template.resolves_with,
            "a10": template.a10,
        }
    folder = os.environ.get(SPEC_DIR_VARIABLE)
    if folder:
        spec_file = Path(folder).parent / SPEC_FILE
        if not spec_file.is_file():
            pytest.skip(f"{SPEC_DIR_VARIABLE} must name the SX3_examples folder, which sits next to the SX3 specification file (the parent lacks {SPEC_FILE})")
        assert section5_rows(spec_file.read_text(encoding="utf-8")) == copied  # the copy equals the specification itself


def test_x1_every_json_example_input_and_output_says_synthetic():
    for path in sorted((PACKAGE_DIR / "examples").rglob("*.json")):
        raw = read_json(path)
        assert "SYNTHETIC" in str(raw.get("_header", "")) + str(raw.get("_label", "")), path.name
    for path in sorted((TEST_GOLDEN / "spec").glob("*.json")):
        assert read_json(path)["_label"].startswith("SYNTHETIC EXAMPLE"), path.name
