"""FIX09A (VER29A-005): the report package and the S05 package show a typed gene symbol or disease id bare under one token rule, in two copies.

`genoarch_report` does not import `genoarch_reconcile`, so its `sentence_slot` copies the rule of `genoarch_reconcile.reconcile._slot`, and each package tests
only its own expected strings. This root test is the one place where both packages import together: it compares the two over one fixed list of values and
compares the shape and the cut length of the two copies. The list holds plain tokens, hyphen, underscore and dot phrases that stand bare in both copies
(whether a plain token may stand bare is the owner's open question OWN05-275: the test records that the copies agree, not that the rule is right) and values
outside the shape. All values are synthetic.
"""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PACKAGES = ROOT / "packages"
for _name in ("genoarch_report", "genoarch_reconcile", "genoarch_schema", "genoarch_prov", "genoarch_interop", "genoarch_qa", "genoarch_dossier",
              "genoarch_phenotyping", "genoarch_dag"):
    _path = str(PACKAGES / _name)
    if _path not in sys.path:
        sys.path.append(_path)
if str(ROOT / "core") not in sys.path:
    sys.path.append(str(ROOT / "core"))

compose = importlib.import_module("genoarch_report.compose")
reconcile_module = importlib.import_module("genoarch_reconcile.reconcile")  # not the package attribute, which is the function of the same name
REPORT_SHAPE = compose._PLAIN_TOKEN
RECONCILE_SHAPE = reconcile_module._IDENTIFIER

LABELS = ("gene from the input", "disease id from the input")
VALUES = [
    "GENE_A", "BRCA1", "SYNTH:0001", "MONDO:0000000", "a", "a" * 40,  # plain tokens, up to the 40 characters of the shape
    "this-reads-like-a-sentence", "this_reads_like_a_sentence", "this.reads.like.a.sentence",  # hyphen, underscore and dot phrases: bare in both copies
    "a" * 41, "A" * 64, "canary@qz7", "has a space", "two  spaces", " lead", "trail ", "", "-start", "_start", "x" * 80, "x" * 81,  # outside the shape
    'quote"inside', "tab\there", "line\nbreak", "ctrl\x00char", "bidi\u202eflip", "zero\u200bwidth", "\u00fcmlaut", "w" * 100,
    "w" * 76 + " " + "z" * 10, "w" * 77 + " " + "z" * 10,  # cut after 77 characters: once on a space, once on a letter
]


def test_the_report_slot_and_the_reconcile_slot_give_the_same_text_for_every_value_of_the_fixed_list():
    differences = [
        (value, label, compose.sentence_slot(value, label), reconcile_module._slot(value, label))
        for label in LABELS
        for value in VALUES
        if compose.sentence_slot(value, label) != reconcile_module._slot(value, label)
    ]
    assert differences == []
    assert REPORT_SHAPE.pattern == RECONCILE_SHAPE.pattern
    assert compose.SLOT_QUOTE_LIMIT == reconcile_module.INPUT_QUOTE_LIMIT
    assert len(set(VALUES)) == len(VALUES)  # the list holds no value twice
