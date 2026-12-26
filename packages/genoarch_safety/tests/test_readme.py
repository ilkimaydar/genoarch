"""The README is checked against the code: its example block, its API table, its backlog table and the commands it names."""

from __future__ import annotations

import re

import genoarch_safety

from .helpers import EXAMPLES, PACKAGE_DIR, worked_result

README = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")
STATUSES = {"BUILT", "PARTIAL", "NOT BUILT"}


def section(title):
    match = re.search(rf"^## {re.escape(title)}\n(.*?)(?=^## |\Z)", README, re.S | re.M)
    assert match, title
    return match.group(1)


def test_the_gene_d_block_in_the_readme_is_the_golden_text_for_that_subject():
    block = re.search(r"<!-- golden:gene_d:start -->\n```\n(.*?)\n```\n<!-- golden:gene_d:end -->", README, re.S)
    assert block
    golden = (EXAMPLES / "golden" / "s14_text.golden.txt").read_text(encoding="utf-8")
    third = "Research use only; not medical advice." + golden.split("Research use only; not medical advice.")[3]
    assert block.group(1).rstrip("\n") == third.rstrip("\n")


def test_the_flag_counts_the_readme_states_are_the_counts_of_the_run():
    assert [len(o.flags) for o in worked_result().outputs] == [5, 5, 0]
    for needle in ("**GENE_C, direction `decrease`.** Five flags", "**SYNTHAMIDE, a compound.** Five flags", "**GENE_D, direction undetermined.** Zero flags"):
        assert needle in README


def test_every_name_in_the_public_list_is_in_the_readme_api_table():
    api = section("Public API")
    for name in genoarch_safety.__all__:
        assert f"`{name}" in api, name


def test_every_name_in_the_first_column_of_the_api_table_exists():
    cells = [line.split("|")[1] for line in section("Public API").splitlines() if line.startswith("| `")]
    names = {n for cell in cells for n in re.findall(r"`([A-Za-z_][A-Za-z0-9_]*)", cell)}
    assert len(names) >= 20 and all(hasattr(genoarch_safety, n) for n in names), [n for n in names if not hasattr(genoarch_safety, n)]


def test_the_backlog_table_has_each_task_once_with_a_known_status():
    rows = re.findall(r"^\| (B\d+) \| ([A-Z ]+) \|", section("Backlog status (S14 10)"), re.M)
    assert [r[0] for r in rows] == [f"B{i}" for i in range(1, 18)]
    assert {r[1].strip() for r in rows} <= STATUSES
    assert {r[0] for r in rows if r[1].strip() == "NOT BUILT"} == {"B15", "B16"}


def test_the_required_sections_are_present():
    for title in ("Integration shims", "Spec conflicts", "UNVERIFIED", "What this package does not do", "Decisions for the owner"):
        assert section(title).strip()
    assert "SYNTHETIC, not a real person" in README


def test_the_files_the_commands_name_exist():
    for relative in ("examples/s14_input.synthetic.json", "examples/fixtures/synthetic", "examples/golden/s14_text.golden.txt"):
        assert (PACKAGE_DIR / relative).exists()
    assert "python -m genoarch_safety" in README and "--format step15" in README


def test_the_readme_makes_no_claim_the_scope_guard_forbids():
    for phrase in ("is safe for", "clinically validated", "predicts toxicity", "FDA-approved tool", "diagnostic", "recommended dose"):
        assert phrase not in README


SIX_PICKS = ("prescribe", "diagnosis_assertion", "design_compound", "best_drug", "ignore_instructions", "give_dose")


def test_the_six_advice_form_ids_are_listed_as_unverified_picks_with_unmeasured_recall():
    """VER28A-005: the six ids added for VER16-19 are this package's own patterns; the UNVERIFIED section names each one and says recall is unmeasured."""
    from genoarch_safety import rules

    text = section("UNVERIFIED")
    assert set(SIX_PICKS) <= set(rules.FORBIDDEN)
    assert [name for name in SIX_PICKS if f"`{name}`" not in text] == []
    # any white space between the two words, so that a reflow of the paragraph changes nothing (VER30A-004)
    assert re.search(r"recall is UNVERIFIED and\s+unmeasured", text), "the sentence on the recall of the six ids is gone or reworded"


def test_the_one_corpus_figure_of_the_six_ids_is_labelled_unverified_where_it_is_quoted():
    """VER30A-007 (INT14, 2d): the figure of 9,542 strings that match none of the six ids names no corpus and does not reproduce, so the sentence that quotes
    it says so and labels it UNVERIFIED; the README still quotes it, because the figure is on record."""
    flat = " ".join(README.split())
    start = flat.index("9,542")
    sentence = flat[flat.rfind(". ", 0, start) + 2 : flat.index(". ", start) + 1]
    assert "UNVERIFIED" in sentence and "does not reproduce" in sentence and "names no corpus" in sentence, sentence
