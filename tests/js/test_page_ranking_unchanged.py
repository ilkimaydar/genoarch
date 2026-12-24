"""IMP13 changes markup, styles and scripts around the result, never a number or a rank.

tests/fixtures/page_ranking_before_imp13.json holds what the page showed for thirteen SYNTHETIC phenotype lists: the ranked rows of the gene, disease,
next-phenotype and hypothesis tables as text, the summary, and the size and sha256 of the text that "Copy results as JSON" puts on the clipboard. The tests set
the same lists on the page of this tree and compare. The export hash covers the whole result with its provenance, input and data-notice blocks, so one changed
digit anywhere fails it; the readable parts are compared first so that a failure says what moved.

History of the fixture. IMP13 made it from the page of commit df8f0ad (the base of IMP13). The integration (INT03) regenerated it on the merged page, because
IMP12 changed the wording of the summary, added a "possible duplicate" note to some disease rows and added data_notice.knowledge to the export, and IMP13 did
not know of any of that. Before replacing it, INT03 ran both pages on the same thirteen lists: the old page reproduced the old fixture for all thirteen, the
two pages differed only by those three additions, and the rank, percentage and likelihood-ratio text of every row was identical (the engine file, index,
calibration and method card are byte-identical between df8f0ad and the merged tree, and tests/js/test_ranking_unchanged.py passes). The fixture keeps, in
"previous_fixture", the hash of the file it replaced and one digest per list of the number tokens of the old rows;
test_the_numbers_are_those_of_the_fixture_it_replaced recomputes the digests from the new rows, so the claim stays checkable after the old file is gone
from the working tree.

INT08 (integration r8) regenerated it a second time, for two page changes that were made on purpose: the open-world sentence of the summary now also gives the
strict abstain rate (UX03-17, 13 summaries), and the export of the built-in example list now carries input.source (UX03-12, one export hash). The edit was
checked before it was kept: for the eight lists of the committed index the edited fixture equals what the page prints, the export of the other twelve lists
is byte-identical, and the number digest above still equals previous_fixture once the added parenthetical is left out.

The fixture is made by tests/js/a11y_check.mjs (scenario page_ranking) on this tree's web/. Needs jsdom (except the first two tests).
The engine itself is covered by tests/js/test_ranking_unchanged.py (IMP10), which this file does not repeat.
"""
from __future__ import annotations

import hashlib
import json
import re

from a11y_helpers import FIXTURES, a11y_session, real_index_or_skip  # noqa: F401

GOLDEN = json.loads((FIXTURES / "page_ranking_before_imp13.json").read_text())
FIELDS = ("genes", "diseases", "next", "hypotheses", "summary", "status", "terms_in_list")


def compare(name: str, before: dict, now: dict) -> None:
    for field in FIELDS:  # the readable parts first
        assert now[name][field] == before[name][field], f"{name}: {field} changed"
    assert (now[name]["export_bytes"], now[name]["export_sha256"]) == (before[name]["export_bytes"], before[name]["export_sha256"]), (
        f"{name}: the exported result is not byte-identical")


def test_the_fixture_is_synthetic_and_covers_both_indexes():
    assert re.fullmatch(r"[0-9a-f]{7,40}", GOLDEN["base_commit"]) and GOLDEN["previous_fixture"]["base_commit"] == "df8f0ad" and "SYNTHETIC" in GOLDEN["note"]
    assert len(GOLDEN["mini"]["patients"]) == 5 and len(GOLDEN["real"]["patients"]) == 8
    assert any(len(p["absent"]) for key in ("mini", "real") for p in GOLDEN[key]["patients"])  # the Absent control is part of the comparison
    assert any(len(p["present"]) == 40 for p in GOLDEN["real"]["patients"])  # and a long list


TOKEN = re.compile(r"<?-?\d+(?:\.\d+)?%?")
# IMP12 added this note to a disease row (it holds no number of the row) and this sentence to the summary:
DUPLICATE_NOTE = re.compile(r"possible duplicate Same name as [A-Z]+:\d+, listed separately in the index\.")
NO_GENE_SENTENCE = re.compile(
    r" sits on diseases that have no gene linked in this index\. That share goes to no gene, so the genes’ probabilities together fall short of 100% by the "
    r"same amount\. Rows of these diseases are marked “no linked gene” in the Diseases table\."
)


# INT08 (UX03-17) added this parenthetical to the open-world sentence of the summary.
# It holds the strict abstain rate, a number the earlier fixture did not have.
STRICT_ABSTAIN_PARENTHETICAL = re.compile(r" \(and for 30\.0% of the same cases with the case’s own paper withheld\)")


def number_digest(block: dict) -> str:
    """sha256 of every number token (ranks, percentages, scores, ratios, identifiers) of the four tables and the summary, without the IMP12 additions."""
    tokens: list[str] = []
    for field in ("genes", "diseases", "next", "hypotheses"):
        for row in block[field]:
            tokens += TOKEN.findall(DUPLICATE_NOTE.sub("", row))
    tokens += TOKEN.findall(STRICT_ABSTAIN_PARENTHETICAL.sub("", NO_GENE_SENTENCE.sub("", block["summary"])))
    tokens += [str(block["terms_in_list"]), str(block["status"])]
    return hashlib.sha256("\n".join(tokens).encode()).hexdigest()


def test_the_numbers_are_those_of_the_fixture_it_replaced():
    """The ranks, percentages and likelihood ratios of every row of the thirteen lists are the ones of the fixture made before IMP12 and IMP13."""
    before = GOLDEN["previous_fixture"]["numbers_sha256"]
    now = {f"{key}/{name}": number_digest(block) for key in ("mini", "real") for name, block in GOLDEN[key]["expected"].items()}
    assert len(before) == len(now) == 13
    assert now == before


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
