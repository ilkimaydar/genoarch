"""Pointers to regulatory documents (S18 M7): a closed list of ids, read from the S15 table stand-in, dated, never summarised."""

from __future__ import annotations

from genoarch_feasibility import RegulatoryTable, document_pointers
from genoarch_feasibility.vocab import DOCUMENT_POINTER_IDS

from . import builders as B


def test_a_pointer_is_the_id_the_table_version_and_the_two_flags_of_the_row_and_nothing_else(bundle):
    table = RegulatoryTable.model_validate(bundle["regulatory_table"])
    pointers, rows, unverified = document_pointers(["US-ORPHAN-DESIGNATION"], B.ASOF, table)
    assert len(pointers) == len(rows) == 1 and unverified == []
    assert pointers[0].model_dump() == {
        "reg_id": "US-ORPHAN-DESIGNATION",
        "table_version": table.table_version,
        "verified": rows[0].verified,
        "signed_off": rows[0].signed_off,
    }


def test_a_repeated_id_is_shown_once_and_the_order_is_kept(bundle):
    table = RegulatoryTable.model_validate(bundle["regulatory_table"])
    pointers, _, _ = document_pointers(["US-ORPHAN-DESIGNATION", "US-INDIVIDUALIZED-ASO-DRAFT", "US-ORPHAN-DESIGNATION"], B.ASOF, table)
    assert [p.reg_id for p in pointers] == ["US-ORPHAN-DESIGNATION", "US-INDIVIDUALIZED-ASO-DRAFT"]


def test_an_id_outside_the_closed_list_or_the_table_is_not_shown_and_is_flagged(bundle):
    table = RegulatoryTable.model_validate(bundle["regulatory_table"])
    pointers, rows, unverified = document_pointers(["NOT-IN-THE-LIST"], B.ASOF, table)
    assert pointers == [] and rows == [] and "UNVERIFIED:documents:id_not_in_table_at_asof" in unverified
    assert "NOT-IN-THE-LIST" not in DOCUMENT_POINTER_IDS


def test_no_table_means_no_pointer_and_a_flag(bundle):
    pointers, rows, unverified = document_pointers(["US-ORPHAN-DESIGNATION"], B.ASOF, None)
    assert pointers == [] and rows == [] and unverified


def test_nothing_requested_means_nothing_shown(bundle):
    table = RegulatoryTable.model_validate(bundle["regulatory_table"])
    assert document_pointers(None, B.ASOF, table)[0] == [] and document_pointers([], B.ASOF, table)[0] == []


def test_a_row_recorded_after_the_as_of_date_is_hidden(bundle):
    table = RegulatoryTable.model_validate(bundle["regulatory_table"])
    pointers, _, unverified = document_pointers(["US-ORPHAN-DESIGNATION"], "2000-01-01", table)
    assert pointers == [] and "UNVERIFIED:documents:id_not_in_table_at_asof" in unverified
