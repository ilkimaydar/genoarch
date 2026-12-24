"""UX03-12 (DOC01 F09, INT08): a result computed from a built-in example set says so in its exported file.

Before, the page marked an example set in its text (the note above the list, which prints) and the exported JSON and CSV carried no marker, so an archived
file could be taken for a case (UX03 found none in its search of the export). Now, while the phenotype list is exactly the example set, the JSON file
holds input.source (kind, key, label, note) and the CSV file one comment line, '# input_source: ...'. A list the visitor typed, pasted or changed carries
neither. The DOM tests need jsdom (see tests/js/conftest.py); the inputs are the page's own synthetic example sets.
"""
from __future__ import annotations

import json
import re

ARACHNODACTYLY, ECTOPIA, AORTIC = "HP:0001166", "HP:0001083", "HP:0002616"
SOURCE = {"kind": "built-in example set", "key": "marfan", "label": "Marfan-like", "note": "terms chosen for this page, not a patient"}


def exports(dom, **spec):
    out = dom("export_flow", **spec)
    assert out["page_errors"] == []
    return json.loads(out["downloads"][0]["text"]), out["downloads"][1]["text"], json.loads(out["copy_text"])


def test_a_result_from_the_example_set_carries_input_source_in_both_files_and_in_the_copy(dom):
    saved, csv_text, copied = exports(dom)  # the page boots into the Marfan-like example set and nothing is changed
    assert saved["input"]["source"] == SOURCE
    assert copied["input"]["source"] == SOURCE  # the file holds exactly what Copy results as JSON copies
    lines = [ln for ln in csv_text.split("\r\n") if ln.startswith("# input_source:")]
    assert lines == ['# input_source: built-in example set “Marfan-like” (key marfan), terms chosen for this page, not a patient']
    assert csv_text.index("# input_source:") < csv_text.index("# columns:")  # in the preamble, before the table header


def test_a_list_the_visitor_entered_carries_no_example_marker(dom):
    saved, csv_text, copied = exports(dom, terms=[ARACHNODACTYLY, ECTOPIA, AORTIC])
    assert "source" not in saved["input"] and "source" not in copied["input"]
    assert "input_source" not in csv_text
    assert [t["resolved_id"] for t in saved["input"]["terms"]] == [ARACHNODACTYLY, ECTOPIA, AORTIC]


def test_the_marker_is_the_only_key_added_to_the_input_block_and_says_what_the_note_above_the_list_says(dom):
    example, _, _ = exports(dom)
    by_hand, _, _ = exports(dom, terms=[ARACHNODACTYLY, ECTOPIA, AORTIC])
    assert set(example["input"]) - set(by_hand["input"]) == {"source"}
    assert set(by_hand["input"]) - set(example["input"]) == set()
    assert example["input"]["source"]["note"] in "Example phenotype set \u201cMarfan-like\u201d: terms chosen for this page, not a patient."  # the page's own note text
