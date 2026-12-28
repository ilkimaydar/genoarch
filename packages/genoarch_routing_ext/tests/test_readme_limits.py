"""The README names the limits that the code has: what the attestation row lacks (VER28C-005) and which new words are package picks (VER28C-006)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from genoarch_routing_ext.settings import ScopePolicy

PACKAGE = Path(__file__).resolve().parents[1]
README = (PACKAGE / "README.md").read_text(encoding="utf-8")


def test_the_missing_archive_id_is_stated_in_the_readme_and_in_the_scope_docstring():
    # VER22-006 stays an owner row (OWN05-176); the gap is stated, not closed.
    assert "no archive id" in README and "OWN05-176" in README and "one per archive" in README
    assert "no archive id" in ScopePolicy.__doc__ and "one per archive" in ScopePolicy.__doc__


WORDS = ("null_too_small", "larger_null", "ethics_ref_not_a_reference", "MIN_NULL_SIZE")
# The sentence 'the words that go with these two picks are picks too' covers the words that go with the picks. MIN_NULL_SIZE is one of the two picks itself and
# keeps its own label in every sentence that names it (VER34A-003: a new unlabelled sentence that named it after the picks-too sentence stayed green).
COVERED_BY_PICKS_TOO = ("null_too_small", "larger_null", "ethics_ref_not_a_reference")


ITEM_START = re.compile(r"\n(?=[*-] )")
SENTENCE_END = re.compile(r"(?<=[.)])\s+(?=[A-Z`])")


def sentences(block: str) -> list[str]:
    """The sentences of a README paragraph, one list item at a time; a line break inside a sentence is a space."""
    return [s for item in ITEM_START.split(block) for s in SENTENCE_END.split(" ".join(item.split()))]


def labelled_as_a_pick(word: str) -> bool:
    """Every sentence of the README that holds the word calls it a pick and says UNVERIFIED itself, or follows the sentence of its paragraph that says the
    words are picks too (UNVERIFIED). A label elsewhere in the paragraph does not count (VER30B-009; VER33C-004: the paragraph-level reading left MIN_NULL_SIZE
    and the three words of the owner row green when only the label nearest to the word was replaced)."""
    paragraphs = [block for block in README.split("\n\n") if word in block]
    if not paragraphs:
        return False
    for block in paragraphs:
        covered = False
        for sentence in sentences(block):
            if "picks too" in sentence and "UNVERIFIED" in sentence:
                covered = True
            if word in sentence and not (("pick" in sentence.lower() and "UNVERIFIED" in sentence) or (covered and word in COVERED_BY_PICKS_TOO)):
                return False
    return True


@pytest.mark.parametrize("word", WORDS)
def test_the_readme_labels_the_word_as_an_unverified_pick(word):
    # VER28C-006: the words of the VER22-032 and VER22-033 picks are named in the README as picks that no specification names
    # (OWN05-345 lists them; VER33C-002).
    assert labelled_as_a_pick(word), word
