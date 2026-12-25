"""Review VER21 probes made permanent: each test failed on the builder's branch (see the commit message of its fix). SYNTHETIC data only."""

from __future__ import annotations

import pytest
from genoarch_evidence_ext import Transcription, confirm_tables, detect_specification

from .helpers import example_doc
from .test_modules import _listed


@pytest.mark.parametrize("as_of", ["20260101", "2026-W01-1", "2026-1-1", "2026-01-01T00:00", " 2026-01-01"])
def test_an_as_of_date_not_written_yyyy_mm_dd_is_refused_not_read_as_a_date(as_of):
    listed = _listed(example_doc()["cspec_list"])
    with pytest.raises(ValueError) as caught:
        detect_specification(listed, gene="GENE_A", as_of=as_of)
    assert as_of.strip() not in str(caught.value)


def test_a_specification_published_later_is_not_shown_by_a_compact_as_of_date():
    listed = _listed(example_doc()["cspec_list"])
    assert detect_specification(listed, gene="GENE_A", as_of="2026-01-01")["code"] == "SPEC_NOT_YET_PUBLISHED"
    assert detect_specification(listed, gene="GENE_A", as_of="2026-03-01")["found"] is True


def test_two_empty_transcriptions_confirm_nothing():
    out = confirm_tables(Transcription("rev_A", "SYN-CITE-1", "2026-12-01"), Transcription("rev_B", "SYN-CITE-1", "2026-12-02"))
    assert out["status"] == "abstained" and out["tables"] is None and out["abstention"]["code"] == "TRANSCRIPTION_EMPTY"


def test_contradictory_duplicate_rows_give_no_value_and_a_note_not_the_last_row():
    from genoarch_evidence_ext import ConstraintRow, HaploRow, gene_context

    constraint = [ConstraintRow("HGNC:1", "v4.1.1", 0.10), ConstraintRow("HGNC:1", "v4.1.1", 0.90)]
    haplo = [HaploRow("HGNC:1", "2026-06-01", 3), HaploRow("HGNC:1", "2026-06-01", 0)]
    gene = gene_context(["HGNC:1"], constraint, haplo, as_of="2026-12-11")["genes"][0]
    assert gene["constraint"]["reading"] == "no_value" and gene["constraint"]["oe_lof_upper"] is None
    assert gene["constraint"]["notes"][0]["code"] == "CONTRADICTORY_ROWS"
    assert gene["haploinsufficiency"]["hi_score"] is None and gene["haploinsufficiency"]["sufficient_evidence"] is None
    assert gene["haploinsufficiency"]["notes"][0]["code"] == "CONTRADICTORY_ROWS"
    assert "HGNC:1" in gene["haploinsufficiency"]["notes"][0]["message"] and "0.9" not in str(gene) and "0.1" not in str(gene)


def test_the_same_row_given_twice_is_one_row():
    from genoarch_evidence_ext import ConstraintRow, HaploRow, gene_context

    constraint = [ConstraintRow("HGNC:1", "v4.1.1", 0.10), ConstraintRow("HGNC:1", "v4.1.1", 0.10)]
    haplo = [HaploRow("HGNC:1", "2026-06-01", 3), HaploRow("HGNC:1", "2026-06-01", 3)]
    gene = gene_context(["HGNC:1"], constraint, haplo, as_of="2026-12-11")["genes"][0]
    assert gene["constraint"]["reading"] == "below_cutoff" and gene["haploinsufficiency"]["hi_score"] == 3
