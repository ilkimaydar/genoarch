"""The README names each new word of the VER28C-006 batch as an UNVERIFIED package pick
(no specification names it; a note of OWN05-345, column v4_note, lists it)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

README = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
WORDS = ("HUMAN_CLASS_INVALID",)


ITEM_START = re.compile(r"\n(?=[*-] )")
SENTENCE_END = re.compile(r"(?<=[.)])\s+(?=[A-Z`])")


def sentences(block: str) -> list[str]:
    """The sentences of a README paragraph, one list item at a time; a line break inside a sentence is a space."""
    return [s for item in ITEM_START.split(block) for s in SENTENCE_END.split(" ".join(item.split()))]


def labelled_as_a_pick(word: str) -> bool:
    """Every sentence of the README that holds the word calls it a pick and says UNVERIFIED itself; a label in another sentence or list item of the same
    paragraph does not count (VER30B-009; VER33C-004: the paragraph-level reading stayed green when only the label of this item was replaced, because the list
    holds another)."""
    paragraphs = [block for block in README.split("\n\n") if word in block]
    if not paragraphs:
        return False
    return all("pick" in s.lower() and "UNVERIFIED" in s for block in paragraphs for s in sentences(block) if word in s)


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


def test_the_readme_says_that_no_specification_names_the_code_and_that_the_note_of_the_owner_row_lists_it():
    """FIX12A-T03: a note of OWN05-345 lists HUMAN_CLASS_INVALID (FIX08B-O02), so 'no specification or register row names it' was untrue.
    VER34D-010: the word stands in the column v4_note, not in the column named note, so the README says 'a note' and names the column."""
    flat = " ".join(README.split())
    assert "no specification names it; a note of register row OWN05-345 (column v4_note) lists it." in flat
    assert "the note of register row OWN05-345" not in flat
    assert "no specification or register row" not in flat and "register row names it" not in flat


def test_no_other_sentence_about_the_code_says_that_no_register_or_row_names_it():
    """VER34C-001: a README that adds a different sentence saying that no register row names the code is refused, not only the old phrase."""
    assert other_absence_wording(README, WORDS, "no specification names it; a note of register row OWN05-345 (column v4_note) lists it.") == []
