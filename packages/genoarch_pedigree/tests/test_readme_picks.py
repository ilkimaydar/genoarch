"""The README names each new word of the VER28C-006 batch as an UNVERIFIED package pick (no specification names the six codes; OWN05-345 lists them)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

README = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
WORDS = (
    "E_COMBINE_FIGURE",
    "E_COMBINE_BASIS",
    "E_COMBINE_COUNT",
    "E_COMBINE_NOT_SCORED",
    "E_COMBINE_FAMILY",
    "E_COMBINE_RULESET",
    "grid_worst_case",
    "MIN_FAMILIES",
)


# These two words stand in a long paragraph under the heading "UNVERIFIED and package picks": the paragraph says 'picks', but the label UNVERIFIED stands in
# the heading of the section and not in the paragraph, so they keep the section rule below. VER30B-009 is left open for them; no README text is written to
# make them pass (the owner or a documents agent may put the label into the paragraph, and then the words move to the paragraph rule).
SECTION_LABELLED = ("grid_worst_case", "MIN_FAMILIES")


def labelled_as_a_pick(word: str) -> bool:
    """The paragraph that holds the word calls it a pick and says UNVERIFIED itself; a label elsewhere in the section does not count (VER30B-009)."""
    paragraphs = [block for block in README.split("\n\n") if word in block]
    if word in SECTION_LABELLED:
        sections = [section for section in re.split(r"(?m)^## ", README) if word in section]
        return any("pick" in block.lower() for block in paragraphs) and any("UNVERIFIED" in section for section in sections)
    return any("pick" in block.lower() and "UNVERIFIED" in block for block in paragraphs)


# --- shared sentence helper of the pick pins (VER34C-001): five identical copies; tests/docs_user/test_docs_user_fix12c.py compares them ---
ABSENCE = re.compile(
    r"\b(no|none|neither|nor|never|absent|without|lacks?|not)\b[^.]{0,80}\b(registers?|rows?)\b"
    r"|\b(registers?|rows?)\b[^.]{0,80}\b(no|none|neither|nor|never|absent|without|lacks?|not)\b",
    re.IGNORECASE,
)


def blocks_naming(text: str, words) -> list[str]:
    """The list items and paragraphs of a README that name one of the words, on one line each."""
    blocks = re.split(r"\n\s*\n|\n(?=[-*] )", text)
    return [" ".join(block.split()) for block in blocks if any(word in block for word in words)]


def other_absence_wording(text: str, words, expected: str) -> list[str]:
    """Sentences of those blocks that say, beyond the expected clause, that no register or row names something (a different false sentence)."""
    found = []
    for block in blocks_naming(text, words):
        for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z`(\[])", block):
            if ABSENCE.search(sentence.replace(expected, "")):
                found.append(sentence)
    return found
# --- end of the shared sentence helper ---


@pytest.mark.parametrize("word", WORDS)
def test_the_readme_labels_the_word_as_an_unverified_pick(word):
    assert labelled_as_a_pick(word), word


def test_the_readme_says_the_permit_rule_is_provisional_until_the_owner_answers_own05_068():
    # VER28C-010: present and not true blocks, a missing key passes. IMP83 and IMP88 read the register row two ways, so the rule is marked provisional.
    row = [line for line in README.split("\n") if "S02Report" in line and "permits" in line]
    assert row and "provisional" in row[0] and "OWN05-068" in row[0]


def test_the_readme_says_that_no_specification_names_the_six_codes_and_that_the_note_of_the_owner_row_lists_all_six():
    """FIX12A-T03: a note of OWN05-345 lists E_COMBINE_FIGURE and five suffixes (FIX08B-O11), so 'no specification or register row names them' was untrue.
    VER34D-010: they stand in the column v4_note, not in the column named note, so the README says 'a note' and names the column."""
    flat = " ".join(README.split())
    assert "no specification names them; a note of register row OWN05-345 (column v4_note) lists all six, `E_COMBINE_FIGURE` in full" in flat
    assert "the note of register row OWN05-345" not in flat
    assert "and the other five by their suffix" in flat
    assert "no specification or register row" not in flat and "register row names them" not in flat


def test_no_other_sentence_about_the_six_codes_says_that_no_register_or_row_names_them():
    """VER34C-001: a README that adds a different sentence saying that no register row names the codes is refused, not only the old phrase."""
    expected = (
        "no specification names them; a note of register row OWN05-345 (column v4_note) lists all six, "
        "`E_COMBINE_FIGURE` in full and the other five by their suffix"
    )
    assert other_absence_wording(README, [w for w in WORDS if w.startswith("E_COMBINE_")], expected) == []
