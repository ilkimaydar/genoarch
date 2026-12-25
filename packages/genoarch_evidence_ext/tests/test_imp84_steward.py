"""IMP84 steward tests: each test is named after the review finding it makes permanent and failed on the base branch (see the commit message of its fix).

SYNTHETIC data only: nothing here is a real person's data.
"""

from __future__ import annotations

import pytest
from genoarch_evidence_ext import ConstraintRow, HaploRow, ReleaseInfo, choose_release, gene_context

FIXED_AS_OF_MESSAGE = "as_of must be a calendar date written YYYY-MM-DD"
BAD_AS_OF = ["20260101", "2026-W01-1", "2026-1-1", "2026-01-01T00:00", " 2026-01-01", "typed-by-the-caller-1", ""]


# ---- VER21-012: one strict day reader for the as-of text and the release dates of the gnomAD context -----------------------------------------------
@pytest.mark.parametrize("as_of", BAD_AS_OF)
def test_ver21_012_choose_release_reads_only_yyyy_mm_dd_and_repeats_no_text(as_of):
    with pytest.raises(ValueError) as caught:
        choose_release(as_of)
    assert str(caught.value) == FIXED_AS_OF_MESSAGE


@pytest.mark.parametrize("as_of", BAD_AS_OF)
def test_ver21_012_gene_context_reads_only_yyyy_mm_dd_and_repeats_no_text(as_of):
    with pytest.raises(ValueError) as caught:
        gene_context(["HGNC:1"], [], [], as_of=as_of)
    assert str(caught.value) == FIXED_AS_OF_MESSAGE


def test_ver21_012_a_release_listed_with_a_date_not_written_yyyy_mm_dd_is_not_dated():
    # On Python 3.11 and later date.fromisoformat reads 2026-W01-1 as 2025-12-29 (3.10 refuses it): the answer must not depend on the interpreter.
    odd = ReleaseInfo("vOdd", "2026-W01-1", True, 0.40, "SYNTHETIC")
    plain = ReleaseInfo("vPlain", "2025-12-01", True, 0.40, "SYNTHETIC")
    out = choose_release("2026-01-15", (odd, plain))
    assert out["release"] is plain and out["refused"] == ["vOdd"] and out["abstention"] is None
    undated_run = choose_release(None, (odd, plain))
    assert undated_run["release"] is plain and undated_run["refused"] == []


def test_ver21_012_an_empty_release_list_abstains_and_does_not_raise():
    out = choose_release(None, ())
    assert out["release"] is None and out["refused"] == []
    assert out["abstention"]["code"] == "NO_RELEASE_LISTED"
    assert out["abstention"]["resolves_with"] == ["supply_release_list"]
    assert "none" not in out["abstention"]["message"].split()  # the sentence does not name a date that was never given


def test_ver21_012_a_dated_run_with_an_empty_release_list_keeps_its_earlier_refusal_word():
    out = choose_release("2026-01-01", ())
    assert out["release"] is None and out["abstention"]["code"] == "ASOF_BEFORE_FIRST_RELEASE"


def test_ver21_012_gene_context_without_any_release_shows_the_abstention_for_every_gene():
    context = gene_context(
        ["HGNC:2", "HGNC:1"], [ConstraintRow("HGNC:1", "v4.1.1", 0.1)], [HaploRow("HGNC:1", "2026-06-01", 3)], as_of=None, releases=()
    )
    assert [g["hgnc_id"] for g in context["genes"]] == ["HGNC:1", "HGNC:2"]
    for gene in context["genes"]:
        assert gene["constraint"]["reading"] == "no_value" and gene["constraint"]["notes"][0]["code"] == "NO_RELEASE_LISTED"
        assert gene["adds_points"] is False
