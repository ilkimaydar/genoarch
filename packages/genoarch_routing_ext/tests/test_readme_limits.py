"""The README names the limits that the code has: what the attestation row lacks (VER28C-005) and which new words are package picks (VER28C-006)."""

from __future__ import annotations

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


def labelled_as_a_pick(word: str) -> bool:
    """The paragraph that holds the word calls it a pick and says UNVERIFIED itself; a label elsewhere in the same section does not count (VER30B-009)."""
    paragraphs = [block for block in README.split("\n\n") if word in block]
    return any("pick" in block.lower() and "UNVERIFIED" in block for block in paragraphs)


@pytest.mark.parametrize("word", WORDS)
def test_the_readme_labels_the_word_as_an_unverified_pick(word):
    # VER28C-006: the words of the VER22-032 and VER22-033 picks are named in the README as picks that no specification names
    # (OWN05-345 lists them; VER33C-002).
    assert labelled_as_a_pick(word), word
