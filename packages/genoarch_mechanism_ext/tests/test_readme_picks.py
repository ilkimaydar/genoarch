"""The README names each new word of the VER28C-006 batch as a package pick and says it is UNVERIFIED (no specification or register row names it)."""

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


@pytest.mark.parametrize("word", WORDS)
def test_the_readme_labels_the_word_as_an_unverified_pick(word):
    assert labelled_as_a_pick(word), word
