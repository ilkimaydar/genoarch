"""The README names each new word of the VER28C-006 batch as a package pick and says it is UNVERIFIED (no specification or register row names it)."""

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


def labelled_as_a_pick(word: str) -> bool:
    paragraphs = [block for block in README.split("\n\n") if word in block]
    sections = [section for section in re.split(r"(?m)^## ", README) if word in section]
    return any("pick" in block.lower() for block in paragraphs) and any("UNVERIFIED" in section for section in sections)


@pytest.mark.parametrize("word", WORDS)
def test_the_readme_labels_the_word_as_an_unverified_pick(word):
    assert labelled_as_a_pick(word), word
