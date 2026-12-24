"""IMP13 changes markup, styles and scripts around the result, never a number or a rank.

tests/fixtures/page_ranking_before_imp13.json holds what the page of commit df8f0ad (the base of IMP13) showed for thirteen SYNTHETIC phenotype lists:
the ranked rows of the gene, disease, next-phenotype and hypothesis tables as text, the summary, and the size and sha256 of the text that "Copy results as
JSON" puts on the clipboard. The tests set the same lists on the page of this tree and compare. The export hash covers the whole result with its
provenance and input blocks, so one changed digit anywhere fails it; the readable parts are compared first so that a failure says what moved.

The fixture was made by tests/js/a11y_check.mjs (scenario page_ranking) against an export of that commit's web/ (GENOARCH_WEB_DIR). Needs jsdom.
The engine itself is covered by tests/js/test_ranking_unchanged.py (IMP10), which this file does not repeat.
"""
from __future__ import annotations

import json

from a11y_helpers import FIXTURES, a11y_session, real_index_or_skip  # noqa: F401

GOLDEN = json.loads((FIXTURES / "page_ranking_before_imp13.json").read_text())
FIELDS = ("genes", "diseases", "next", "hypotheses", "summary", "status", "terms_in_list")


def compare(name: str, before: dict, now: dict) -> None:
    for field in FIELDS:  # the readable parts first
        assert now[name][field] == before[name][field], f"{name}: {field} changed"
    assert (now[name]["export_bytes"], now[name]["export_sha256"]) == (before[name]["export_bytes"], before[name]["export_sha256"]), (
        f"{name}: the exported result is not byte-identical")


def test_the_fixture_is_synthetic_and_covers_both_indexes():
    assert GOLDEN["base_commit"] == "df8f0ad" and "SYNTHETIC" in GOLDEN["note"]
    assert len(GOLDEN["mini"]["patients"]) == 5 and len(GOLDEN["real"]["patients"]) == 8
    assert any(len(p["absent"]) for key in ("mini", "real") for p in GOLDEN[key]["patients"])  # the Absent control is part of the comparison
    assert any(len(p["present"]) == 40 for p in GOLDEN["real"]["patients"])  # and a long list


def test_the_page_shows_the_same_ranking_on_the_mini_index_as_before_imp13(a11y):
    now = a11y("page_ranking", patients=GOLDEN["mini"]["patients"])
    assert now.pop("page_errors") == []
    assert sorted(now) == sorted(GOLDEN["mini"]["expected"])
    for name in now:
        compare(name, GOLDEN["mini"]["expected"], now)


def test_the_page_shows_the_same_ranking_on_the_committed_index_as_before_imp13(a11y):
    index = real_index_or_skip()
    now = a11y("page_ranking", patients=GOLDEN["real"]["patients"], indexPath=str(index))
    assert now.pop("page_errors") == []
    assert sorted(now) == sorted(GOLDEN["real"]["expected"])
    for name in now:
        compare(name, GOLDEN["real"]["expected"], now)
