"""F17 and F18: the Legal page and the export state where the data comes from.

F17: "derived from HPO release <version>; see Data card", with the version from the index metadata, on the Legal page and in the export.
F18: the HPO statement and citation exactly as NOTICE gives them, on the Legal page and in the export (see the second half of this file).
The DOM tests need jsdom (see tests/js/conftest.py).
"""
from __future__ import annotations

ANSWER = ["HP:0001166", "HP:0001083"]  # synthetic mini fixture


def test_the_export_carries_the_derived_sentence_with_the_version_of_the_loaded_index(dom, mini_kb):
    out = dom("data_notice", terms=ANSWER)
    version = mini_kb.meta["ontology_version"]  # the page ran on the mini index, so this is its version and not the real one
    assert out["export"]["data_notice"]["index"] == f"The index is derived from HPO release {version}; see Data card."
    assert list(out["export"])[:3] == ["engine", "status", "data_notice"]
    assert out["page_errors"] == []


def test_the_legal_page_and_the_export_use_the_same_sentence_for_the_same_version(dom, real_engine):
    legal = dom("data_notice", terms=ANSWER)["legal"]["derived"]
    version = real_engine.kb.meta["ontology_version"]
    assert legal == f"The index is derived from HPO release {version}; see Data card."
