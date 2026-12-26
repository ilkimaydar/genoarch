"""FIX12C pins of the sentences that said that no register row or ops file names something (2026-12-26).

The sweep of FIX12C (VER34D-001 and the third blanket absence claim of its kind) searched the owner registers OWN05 to OWN10 and the spec folder for the words and ids of
every sentence that says that no register row, owner row or specification names them. Five sentences stood in a docs page or a module docstring and were untrue at the tip:
the IMP86 note (VER34D-015: OWN05-331 holds the S06 question), the heading of section 3 of the IMP73 note and the docstring of genoarch_landscape_ext/audit.py (OWN05-102
holds the echo question), and the IMP84 and IMP94 notes (a note of OWN05-345 lists their words). Each pin reads the new words (present) and the old words (absent).
"""
# ruff: noqa: E501  (the quoted sentences of the notes read better on one line, as in the other files of this folder)
from __future__ import annotations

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
        "gone": ["No stage specification or ops file names it"],
        "present": ["No stage specification names it (a note of register row OWN05-345, column v4_note, lists it: IMP84; FIX08C-OWN01, -OWN02)"],
    },
    "docs/impl/IMP94/PATCH_NOTES.md": {
        "gone": ["No stage specification or ops file names them"],
        "present": ["No stage specification names them (a note of register row OWN05-345, column v4_note, lists them: IMP94; FIX08C-OWN03 to -OWN05)"],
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
