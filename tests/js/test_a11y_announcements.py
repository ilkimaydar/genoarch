"""F26 (WCAG 4.1.3): the phenotype list is no longer a live region, and a change of the list is said once, naming only what changed.

Before, `<ul id="term-list" aria-live="polite">` was rebuilt on every change, so a screen reader could read the whole list again. Now a hidden polite
status line (#list-status) says a removal, a changed status, Clear all and a loaded example. Additions are said by the line under the search box
(#input-status), which has been a visible polite status since IMP10 F08 and also gives the count of suggestions and "No HPO term matches ...", so no second
hidden line was added for those: it would be read twice. The text of the lines is tested; what a screen reader does with them is NOT: no NVDA, JAWS,
VoiceOver or TalkBack run was made, and real announcement behaviour is UNVERIFIED. Needs jsdom.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from a11y_helpers import ROOT, a11y_session  # noqa: F401

TERMS = ["HP:0001166", "HP:0001083", "HP:0002616"]  # synthetic list of three terms of the mini fixture
SCENARIO = dict(terms=TERMS, query_many="seiz")


def test_the_term_list_is_not_a_live_region_and_the_list_status_is_a_hidden_polite_status(a11y):
    out = a11y("list_status", **SCENARIO)
    assert out["page_errors"] == []
    assert out["list_aria_live"] is None
    assert out["status_attrs"] == {"role": "status", "live": "polite", "atomic": "true", "sr_only": True}
    html = (ROOT / "web" / "index.html").read_text()
    assert '<ul id="term-list" class="term-list"></ul>' in html and 'id="term-list" class="term-list" aria-live' not in html


def test_a_changed_status_is_said_for_that_term_only(a11y):
    steps = a11y("list_status", **SCENARIO)["steps"]
    assert steps["absent"]["list_status"] == "Ectopia lentis marked absent. 2 present, 1 absent."
    assert steps["present"]["list_status"] == "Ectopia lentis marked present. 3 present, 0 absent."
    for step in ("absent", "present"):  # the other terms of the list are not named
        assert "Arachnodactyly" not in steps[step]["list_status"] and "Aortic" not in steps[step]["list_status"]


def test_a_removal_names_the_removed_term_and_not_the_rest_of_the_list(a11y):
    out = a11y("list_status", **SCENARIO)
    say = out["steps"]["remove"]["list_status"]
    assert say == "Removed Arachnodactyly. 2 present, 0 absent."
    assert "Ectopia" not in say and "Aortic" not in say
    assert out["steps"]["remove"]["names"] == ["Ectopia lentis", "Aortic root aneurysm"]


def test_an_example_and_clear_all_are_said_in_one_short_sentence_each(a11y):
    steps = a11y("list_status", **SCENARIO)["steps"]
    assert steps["example"]["list_status"].startswith("Loaded the example “Febrile and myoclonic seizures”. ")
    assert steps["example"]["list_status"].endswith(" present, 0 absent.") and len(steps["example"]["list_status"]) < 100
    n = len(steps["example"]["names"])
    assert steps["clear"]["list_status"] == f"Removed all {n} phenotype{'s' if n != 1 else ''}."
    assert steps["clear"]["names"] == []


def test_adding_terms_is_said_by_the_line_under_the_search_box_not_twice(a11y):
    out = a11y("list_status", **SCENARIO)
    paste = out["after_paste"]
    assert paste["input_status"].startswith("Read 3 entries. Added 3 phenotypes:")  # said by #input-status
    assert "Added" not in paste["list_status"]  # and not repeated by the list status


def test_the_count_of_suggestions_and_no_match_are_said_by_the_visible_status_line_under_the_search_box(a11y):
    search = a11y("list_status", **SCENARIO)["search"]
    assert (search["role"], search["live"]) == ("status", "polite")
    assert search["many"].startswith("3 suggestions.")
    assert search["none"].startswith("No HPO term matches “qqqzzzxx”.")


def test_the_message_builders_name_one_term_and_handle_an_empty_list(node):
    code = ("const A = require(process.argv[1]); process.stdout.write(JSON.stringify([A.removedMessage('X', '2 present, 0 absent'), A.removedMessage('X', ''),"
            " A.markedMessage('Y', 'absent', '1 present, 1 absent'), A.clearedMessage(1), A.clearedMessage(0),"
            " A.exampleMessage('“E”', '4 present, 0 absent')]))")
    out = json.loads(subprocess.run([node, "-e", code, str(Path(ROOT / "web" / "js" / "a11y.js"))], capture_output=True, text=True, check=True).stdout)
    assert out == ["Removed X. 2 present, 0 absent.", "Removed X. No phenotypes are left.", "Y marked absent. 1 present, 1 absent.",
                   "Removed all 1 phenotype.", "The phenotype list was already empty.", "Loaded the example “E”. 4 present, 0 absent."]
