"""The README names each new word of the VER28C-006 batch as an UNVERIFIED package pick (no specification names the three codes; OWN05-345 lists them)."""

from __future__ import annotations

from pathlib import Path

import pytest

README = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
WORDS = ("CASE_REF_INVALID", "ENTRIES_INVALID", "ENTRY_INVALID")


def labelled_as_a_pick(word: str) -> bool:
    """The paragraph that holds the word calls it a pick and says UNVERIFIED itself; a label elsewhere in the same section does not count (VER30B-009)."""
    paragraphs = [block for block in README.split("\n\n") if word in block]
    return any("pick" in block.lower() and "UNVERIFIED" in block for block in paragraphs)


@pytest.mark.parametrize("word", WORDS)
def test_the_readme_labels_the_word_as_an_unverified_pick(word):
    assert labelled_as_a_pick(word), word


def test_the_readme_says_that_no_specification_names_the_three_codes_and_that_the_note_of_the_owner_row_lists_them():
    """FIX12A-T03: a note of OWN05-345 lists the three codes (FIX08B-O10), so 'no specification or register row names them' was untrue.
    VER34D-010: they stand in the column v4_note, not in the column named note, so the README says 'a note' and names the column."""
    flat = " ".join(README.split())
    assert "no specification names them; a note of register row OWN05-345 (column v4_note) lists them." in flat
    assert "the note of register row OWN05-345" not in flat
    assert "no specification or register row" not in flat and "register row names them" not in flat
