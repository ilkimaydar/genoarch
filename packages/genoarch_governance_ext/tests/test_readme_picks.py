"""The README says what the specification and the owner register hold for the two denial words (VER34D-001).

`unknown_principal` and `unknown_action` are words of the reference evaluator. No stage specification names them. The owner-register row OWN05-359
(FIX08A-O01) asks whether the SF2 section 2 code list gains them, so the old sentence 'no stage specification and no owner-register row names them' was untrue
(the same kind of blanket absence claim as FIX12A-T03 and VER34B-001). The pins below fix the new sentence and refuse any other sentence of the same list item
that says that no register or row names something (VER34C-001). They decide no word: whether the spec lists the words is the spec owner's choice (VER28A-004).
"""

from __future__ import annotations

import re
from pathlib import Path

README = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
WORDS = ("unknown_principal", "unknown_action")
EXPECTED = (
    "They are reference-evaluator words: no stage specification names them; the owner-register row OWN05-359 (FIX08A-O01) asks "
    "whether the SF2 section 2 code list gains them, and no one has reviewed them."
)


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


def test_the_readme_says_that_no_specification_names_the_denial_words_and_that_the_owner_row_asks_about_them():
    """VER34D-001: OWN05-359 (FIX08A-O01) names both words in its question, so 'no stage specification and no owner-register row names them' was untrue."""
    flat = " ".join(README.split())
    assert EXPECTED in flat
    assert "no owner-register row names them" not in flat and "no stage specification and no owner-register row" not in flat
    assert all(word in " ".join(blocks_naming(README, WORDS)) for word in WORDS)


def test_no_other_sentence_about_the_denial_words_says_that_no_register_or_row_names_them():
    """VER34C-001: the pin refuses a different false sentence in the same list item, not only the old phrase."""
    assert other_absence_wording(README, WORDS, EXPECTED) == []
