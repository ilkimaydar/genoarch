"""VER28D-006: five words that two R14 stewards coined without a specification value are marked UNVERIFIED in their patch notes.

NO_RELEASE_LISTED (with the action token supply_release_list) was picked for VER21-012 (IMP84); NOTHING_CHECKED, NOT_A_LIST and BAD_ROW for VER15-14 (IMP94).
No stage specification names them. The test reads the notes and the code files only: each word has one table row in the notes of its steward that says
UNVERIFIED and names the file that holds the word, and the word is still in that file, so a renamed word cannot leave a stale note behind.
"""

from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = "packages/genoarch_evidence_ext/genoarch_evidence_ext/"
RUNPOLICY = "packages/genoarch_runpolicy/genoarch_runpolicy/"
WORDS = [
    ("IMP84", "NO_RELEASE_LISTED", EVIDENCE + "wording.py"),
    ("IMP84", "NO_RELEASE_LISTED", EVIDENCE + "context.py"),
    ("IMP84", "supply_release_list", EVIDENCE + "context.py"),
    ("IMP94", "NOTHING_CHECKED", RUNPOLICY + "guard.py"),
    ("IMP94", "NOT_A_LIST", RUNPOLICY + "chain.py"),
    ("IMP94", "BAD_ROW", RUNPOLICY + "chain.py"),
]


def _rows(steward: str, word: str) -> list[str]:
    text = (ROOT / "docs" / "impl" / steward / "PATCH_NOTES.md").read_text(encoding="utf-8")
    return [line for line in text.splitlines() if line.startswith("|") and f"`{word}`" in line and "UNVERIFIED" in line]


@pytest.mark.parametrize("steward,word,source", WORDS)
def test_the_word_is_in_its_code_file_and_has_an_unverified_row_that_names_the_file(steward, word, source):
    assert word in (ROOT / source).read_text(encoding="utf-8")
    rows = _rows(steward, word)
    assert len(rows) == 1, (steward, word, rows)
    assert source.split("packages/", 1)[1].split("/", 1)[1] in rows[0], rows[0]  # the row names the file below the packages folder


def test_the_notes_say_that_the_owner_list_should_carry_the_words():
    for steward in ("IMP84", "IMP94"):
        text = " ".join((ROOT / "docs" / "impl" / steward / "PATCH_NOTES.md").read_text(encoding="utf-8").split())
        assert "OWN05-345" in text and "VER28D-006" in text, steward
