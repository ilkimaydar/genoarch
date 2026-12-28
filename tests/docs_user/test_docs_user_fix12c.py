"""FIX12C pins of the sentences that said that no register row or ops file names something (2026-12-26).

The sweep of FIX12C (VER34D-001 and the third blanket absence claim of its kind) searched the owner registers OWN05 to OWN10 and the spec folder for the words and ids of
every sentence that says that no register row, owner row or specification names them. Five sentences stood in a docs page or a module docstring and were untrue at the tip:
the IMP86 note (VER34D-015: OWN05-331 holds the S06 question), the heading of section 3 of the IMP73 note and the docstring of genoarch_landscape_ext/audit.py (OWN05-102
holds the echo question), and the IMP84 and IMP94 notes (a note of OWN05-345 lists their words). Each pin reads the new words (present) and the old words (absent).
FIX12D adds one more IMP84 sentence (VER34F-001 sweep): 'not in the accepted list of OWN05-084' said that an open row holds an accepted list; the row asks the owner to accept a list of themes.
FIX12D also rewords the last sentence of the IMP84 and IMP94 paragraphs (VER34F-008): 'The owner list should carry them' became 'OWN05-345 is the owner row that holds them', with what it holds.
"""
# ruff: noqa: E501  (the quoted sentences of the notes read better on one line, as in the other files of this folder)
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

SITES = {
    "docs/impl/IMP86/PATCH_NOTES.md": {
        "gone": ["No register row names it."],
        "present": ["The owner-register row OWN05-331 holds this question (proposed by this note as VER13-027)."],
    },
    "docs/impl/IMP73/PATCH_NOTES.md": {
        "gone": ["VER16-06; no register id)"],
        "present": ["(VER16-05, VER16-06; the owner-register row OWN05-102 holds the question)"],
    },
    "docs/impl/IMP84/PATCH_NOTES.md": {
        "gone": ["No stage specification or ops file names it", "it is not in the accepted list of OWN05-084", "The owner list should carry it", "or a sibling row"],
        "present": [
            "No stage specification names it (a note of register row OWN05-345, column v4_note, lists it: IMP84; FIX08C-OWN01, -OWN02)",
            "it is not in the list of themes that OWN05-084 asks the owner to accept at their IFC04 defaults",
            "OWN05-345 is the owner row that holds it with the other words and limits that the R14 stewards picked: it holds the open owner question and the default taken (all stand as picked, labelled UNVERIFIED), and the row is still open.",
        ],
    },
    "docs/impl/IMP94/PATCH_NOTES.md": {
        "gone": ["No stage specification or ops file names them", "The owner list should carry them", "or a sibling row"],
        "present": [
            "No stage specification names them (a note of register row OWN05-345, column v4_note, lists them: IMP94; FIX08C-OWN03 to -OWN05)",
            "OWN05-345 is the owner row that holds them with the other words and limits that the R14 stewards picked: it holds the open owner question and the default taken (all stand as picked, labelled UNVERIFIED), and the row is still open.",
        ],
    },
    "packages/genoarch_landscape_ext/genoarch_landscape_ext/audit.py": {
        "gone": ["is an open decision with no register id yet"],
        "present": ["is an open decision (the owner-register row OWN05-102 holds the question; the review names it)"],
    },
}


def test_the_notes_and_the_docstring_say_which_owner_row_holds_the_question_and_no_longer_say_that_no_row_names_it():
    for path, words in SITES.items():
        text = " ".join((ROOT / path).read_text(encoding="utf-8").split())
        assert [w for w in words["gone"] if w in text] == [], path
        assert [w for w in words["present"] if w not in text] == [], path


HELPER_FILES = (
    "packages/genoarch_governance_ext/tests/test_readme_picks.py",
    "packages/genoarch_mechanism_ext/tests/test_readme_picks.py",
    "packages/genoarch_pedigree/tests/test_readme_picks.py",
    "packages/genoarch_svcnv_ext/tests/test_readme_picks.py",
    "tests/docs_user/test_docs_user_fix09b.py",
)
HELPER_BEGIN, HELPER_END = "# --- shared sentence helper", "# --- end of the shared sentence helper ---"


def helper_block(path: str) -> str:
    text = (ROOT / path).read_text(encoding="utf-8")
    return text[text.index(HELPER_BEGIN) : text.index(HELPER_END)]


def test_the_five_pick_pins_carry_one_identical_sentence_helper_and_it_flags_a_different_absence_sentence():
    """VER34C-001: a test file of a package cannot import a helper of another package or of the root folder, so the helper is copied; this test keeps the copies equal and checks what it does."""
    blocks = {path: helper_block(path) for path in HELPER_FILES}
    assert len(set(blocks.values())) == 1, [path for path, block in blocks.items() if block != blocks[HELPER_FILES[0]]]
    scope: dict = {"re": re}
    exec(blocks[HELPER_FILES[0]], scope)  # noqa: S102 (our own test helper text, no input)
    expected = "no specification names it; a note of register row OWN05-345 (column v4_note) lists it."
    readme = "* The code `X_ONE` is a pick, UNVERIFIED: " + expected + "\n* Other item.\n"
    assert scope["other_absence_wording"](readme, ("X_ONE",), expected) == []
    assert scope["other_absence_wording"](readme + "", ("X_ONE",), "") != []  # without the expected clause the same sentence says that no register names something
    worse = readme.replace(expected, expected + " The owner register holds no row for it.")
    assert scope["other_absence_wording"](worse, ("X_ONE",), expected) != []
    unrelated = readme + "\nA paragraph about other words: no row is written here.\n"
    assert scope["other_absence_wording"](unrelated, ("X_ONE",), expected) == []  # only blocks that name one of the words are read
