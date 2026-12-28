"""Document keys and cross-source de-duplication (S11 M1, B5)."""

import copy

import pytest
from genoarch_compounds import (
    ActivityRow,
    DocumentRef,
    collapse_copies,
    document_key,
    resolve_document_keys,
)

from .helpers import rows_of, s11_doc


def make(ref, source="chembl", compound="SYN-A", **doc):
    return ActivityRow.model_validate(
        dict(
            ref=ref,
            source=source,
            compound=compound,
            document=doc,
            year=2010,
            standard_type="Ki",
            relation="=",
            pchembl=7.0,
            assay="a1",
            licence_class="C",
            pin="SYN-1",
        )
    )


def test_the_key_is_the_doi_else_the_pmid_else_the_chembl_document_else_the_aid():
    assert document_key(DocumentRef(doi="10.0000/SYN.D1", pmid="1", aid="2")) == "doi:10.0000/syn.d1"
    assert document_key(DocumentRef(pmid="1", chembl_document="SYN-D", aid="2")) == "pmid:1"
    assert document_key(DocumentRef(chembl_document="SYN-D", aid="2")) == "chembl_doc:SYN-D"
    assert document_key(DocumentRef(aid="2")) == "aid:2"


def test_rows_that_share_any_identifier_merge_whatever_the_order():
    rows = [make("a", doi="10.0000/x.1", pmid="11"), make("b", source="bindingdb", pmid="11"), make("c", source="pubchem", chembl_document="SYN-D1", pmid="11")]
    for ordered in (rows, rows[::-1], [rows[1], rows[2], rows[0]]):
        keys = resolve_document_keys(ordered)
        assert set(keys.values()) == {"doi:10.0000/x.1"}


def test_unrelated_documents_stay_apart():
    keys = resolve_document_keys([make("a", doi="10.0000/x.1"), make("b", doi="10.0000/x.2"), make("c", aid="5")])
    assert len(set(keys.values())) == 3


def test_the_doi_is_compared_without_case():
    keys = resolve_document_keys([make("a", doi="10.0000/ABC"), make("b", source="bindingdb", doi="10.0000/abc")])
    assert len(set(keys.values())) == 1


def test_two_rows_with_one_source_and_ref_are_refused():
    with pytest.raises(ValueError):
        resolve_document_keys([make("a", doi="10.0000/x.1"), make("a", doi="10.0000/x.2")])


def test_the_same_ref_in_two_sources_is_two_rows():
    keys = resolve_document_keys([make("a", doi="10.0000/x.1"), make("a", source="bindingdb", doi="10.0000/x.1")])
    assert set(keys) == {"a@chembl", "a@bindingdb"}


def test_collapse_copies_keeps_the_chembl_row_and_counts_the_dropped_copy():
    rows = [make("r2", source="bindingdb", doi="10.0000/x.1"), make("r1", doi="10.0000/x.1")]
    kept, dropped = collapse_copies(rows)
    assert dropped == 1 and [r.source for r in kept] == ["chembl"]


def test_collapse_copies_keeps_rows_that_differ():
    different = ActivityRow.model_validate(dict(rows_of(s11_doc())[0], ref="zz", pchembl=7.9))
    base = ActivityRow.model_validate(rows_of(s11_doc())[0])
    kept, dropped = collapse_copies([base, different])
    assert dropped == 0 and len(kept) == 2


def test_the_example_has_one_collapsible_copy():
    rows = [ActivityRow.model_validate(r) for r in rows_of(s11_doc())]
    kept, dropped = collapse_copies(copy.deepcopy(rows))
    assert dropped == 1 and len(kept) == 13
