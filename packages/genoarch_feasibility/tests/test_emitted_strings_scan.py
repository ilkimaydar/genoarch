"""Every emitted string of every example note is scanned for recommendation and design wording (S18 section 8, test D1; backlog S18-10).

Two scans run: the lint stand-in over every key and value (and over the Markdown, line by line), and a strict literal-word scan with no negator allowance,
applied after the fixed texts (which may say what the note does not do) are cut out. The note's own fields therefore never contain these words at all.
"""

from __future__ import annotations

import json
import re

from genoarch_feasibility import lint, lint_obj, render_markdown
from genoarch_feasibility.lint import emitted_strings
from genoarch_feasibility.vocab import FORBIDDEN_OUTPUT_KEYS, TEXTS

STRICT_WORDS = [
    "recommend", "advise", "should", "must", "prescrib", "eligib", "qualif", "suitable", "candidate for", "cure", "curative", "urgent", "immediately",
    "dose", "dosing", "dosage", r"design(?:s|ed|ing)?\b", "synthesi", "protocol", "guide rna", "grna", "sgrna", "rank", "score", "best", "prefer", "likely",
    "probab",
    "will respond", "effective", "efficacious", "treatment plan", "start treatment", "begin treatment",
]  # fmt: skip
# Entries are regular expressions matched from the start of a word. "design" is matched as a whole word,
# so that a registry id such as ORPHAN-DESIGNATION is not a hit.


def strip_fixed(text: str) -> str:
    for fixed in sorted(TEXTS.values(), key=len, reverse=True):
        text = text.replace(fixed, " ")
    return text


def test_the_lint_finds_nothing_in_any_key_or_value_of_any_example_note(notes):
    assert {target_id: lint_obj(note) for target_id, note in notes.items()} == {target_id: [] for target_id in notes}


def test_the_lint_finds_nothing_in_any_line_of_any_markdown_rendering(example_run):
    for note in example_run[0].notes:
        assert [(line, lint(line)) for line in render_markdown(note).splitlines() if lint(line)] == []


def test_the_strict_scan_finds_none_of_the_words_outside_the_fixed_texts(notes, example_run):
    haystacks = {}
    for target_id, note in notes.items():
        haystacks[target_id] = " ".join(text for _, text in emitted_strings(note))
    for note in example_run[0].notes:
        haystacks["md-" + note.target_id] = render_markdown(note)
    for name, text in haystacks.items():
        remaining = strip_fixed(text).lower()
        found = [word for word in STRICT_WORDS if re.search(r"\b" + word, remaining)]
        assert found == [], (name, found)


def test_the_strict_scan_would_catch_a_planted_word(notes):
    planted = json.dumps(notes["T1"]).lower().replace('"ok"', '"best option"', 1)
    assert [word for word in STRICT_WORDS if re.search(r"\b" + word, strip_fixed(planted))]


def test_no_note_has_a_forbidden_key_anywhere(notes):
    text = json.dumps(notes)
    assert not [name for name in FORBIDDEN_OUTPUT_KEYS if f'"{name}"' in text]


def test_the_fixed_texts_that_name_a_forbidden_idea_say_it_is_not_done():
    mentions = [key for key, text in TEXTS.items() if re.search(r"recommend|design|rank|score|dose", text, re.I)]
    for key in mentions:
        assert re.search(r"\b(not|no|never|neither|nor)\b", TEXTS[key], re.I), key
