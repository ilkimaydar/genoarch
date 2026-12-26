"""The README says which of the three words of the VER22-032 and VER22-033 picks stand in no specification and where the owner register lists them (VER30B-008).

The owner row OWN05-345 names `null_too_small` and `ethics_ref_not_a_reference` in its note, so the old blanket phrase 'in no specification or register row'
was wrong for them. The row is open in the owner registers (who_acts owner; default taken: all stand as picked, labelled UNVERIFIED), so it holds the open
owner question and the default taken and not an answer: the README says 'in no specification; OWN05-345 holds the open owner question about them and the
default taken' and refuses 'the owner's answer' (VER34F-001). For `larger_null` it first kept 'no register row',
but the v4 note of OWN05-345 in the OWN08 register lists the word beside `null_too_small` (FIX08B-O03; VER33C-001), so the README says that a note lists it.
The word stands in the column v4_note and not in the column named note, so the README names the column (VER34A-008). No code word, limit or default changes.
"""

from __future__ import annotations

from pathlib import Path

README = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")


def words_sentence() -> str:
    """The text of the README paragraph from the sentence that introduces the three words to the end of that paragraph, on one line."""
    paragraphs = [block for block in README.split("\n\n") if "`larger_null`" in block]
    assert len(paragraphs) == 1, len(paragraphs)
    flat = " ".join(paragraphs[0].split())
    return flat[flat.index("The words that go with these two picks") :]


def test_the_two_words_that_the_owner_row_names_are_in_no_specification_and_point_to_that_row():
    named, _, _ = words_sentence().partition("`larger_null`")
    assert "`null_too_small`" in named and "`ethics_ref_not_a_reference`" in named
    assert "in no specification" in named and "OWN05-345" in named
    assert "OWN05-345 holds the open owner question about them and the default taken" in named
    assert "owner's answer" not in named and "no register row" not in named


def test_larger_null_is_in_no_specification_and_the_note_of_the_owner_row_lists_it():
    _, _, own = words_sentence().partition("`larger_null`")
    assert "in no specification" in own and "a note of register row OWN05-345 (column v4_note) lists it beside `null_too_small`" in own
    assert "no register row" not in own and "the note of OWN05-345" not in own


def test_the_three_words_are_still_marked_unverified_picks():
    sentence = words_sentence()
    assert "picks too" in sentence and "UNVERIFIED" in sentence
