"""The document and assay split helper (S11 section 1: S12 splits by document or assay; section 8: why rows carry both keys)."""

import copy

import pytest
from genoarch_compounds import ActivityRow, no_leak, split_rows
from genoarch_compounds.documents import resolve_document_keys, row_id
from genoarch_compounds.split import BY_CHOICES, group_keys

from .helpers import rows_of, s11_doc


def example_rows():
    return [ActivityRow.model_validate(r) for r in rows_of(s11_doc())]


@pytest.mark.parametrize("by", BY_CHOICES)
def test_no_document_or_assay_crosses_the_split_on_the_example(by):
    rows = example_rows()
    result = split_rows(rows, by=by, test_fraction=0.4)
    assert no_leak(rows, result, by) is True
    assert sorted(result.train + result.test) == sorted(row_id(r) for r in rows)
    assert not set(result.train) & set(result.test)


def test_the_example_sizes_are_pinned():
    rows = example_rows()
    sizes = {by: (len(r.train), len(r.test)) for by in BY_CHOICES for r in [split_rows(rows, by=by, test_fraction=0.4)]}
    assert sizes == {"document": (7, 7), "assay": (8, 6), "document_or_assay": (10, 4)}


def test_the_split_is_independent_of_the_order_of_the_rows_and_of_nothing_random():
    rows = example_rows()
    first = split_rows(rows, test_fraction=0.4)
    assert split_rows(list(reversed(rows)), test_fraction=0.4) == first
    assert split_rows(copy.deepcopy(rows), test_fraction=0.4) == first


def test_a_different_seed_changes_the_assignment_but_never_breaks_the_rule():
    rows = example_rows()
    seen = set()
    for seed in ("a", "b", "c", "d", "e", "f"):
        result = split_rows(rows, test_fraction=0.4, seed=seed)
        assert no_leak(rows, result)
        seen.add(tuple(result.test))
    assert len(seen) > 1


def test_a_naive_row_split_does_leak_on_the_example_which_is_why_the_helper_exists():
    rows = example_rows()
    half = {row_id(r): ("test" if i % 2 else "train") for i, r in enumerate(rows)}
    docs = resolve_document_keys(rows)
    sides = {}
    leaked = any(sides.setdefault(docs[row_id(r)], half[row_id(r)]) != half[row_id(r)] for r in rows)
    assert leaked


def test_rows_that_share_a_document_with_one_row_and_an_assay_with_another_land_together():
    base = rows_of(s11_doc())[0]
    a = ActivityRow.model_validate(dict(base, ref="a", document={"doi": "10.0000/chain.1"}, assay="assay-1"))
    b = ActivityRow.model_validate(dict(base, ref="b", document={"doi": "10.0000/chain.1"}, assay="assay-2"))
    c = ActivityRow.model_validate(dict(base, ref="c", document={"doi": "10.0000/chain.2"}, assay="assay-2"))
    groups = group_keys([a, b, c], "document_or_assay")
    assert len(set(groups.values())) == 1


def test_the_same_assay_id_in_two_sources_is_two_assays():
    base = rows_of(s11_doc())[0]
    a = ActivityRow.model_validate(dict(base, ref="a", source="chembl", document={"doi": "10.0000/s.1"}, assay="shared"))
    b = ActivityRow.model_validate(
        dict(base, ref="a", source="bindingdb", licence_class="B", provenance="curated", document={"doi": "10.0000/s.2"}, assay="shared")
    )
    assert len(set(group_keys([a, b], "assay").values())) == 2


def test_bad_arguments_are_refused():
    rows = example_rows()
    for fraction in (0.0, 1.0, -0.1, 1.5):
        with pytest.raises(ValueError):
            split_rows(rows, test_fraction=fraction)
    with pytest.raises(ValueError):
        split_rows(rows, by="compound")


def test_an_empty_input_gives_an_empty_split():
    result = split_rows([])
    assert result.train == [] and result.test == [] and no_leak([], result)


def test_no_leak_detects_a_leak():
    rows = example_rows()
    docs = resolve_document_keys(rows)
    by_doc = {}
    for r in rows:
        by_doc.setdefault(docs[row_id(r)], []).append(row_id(r))
    shared = next(ids for ids in by_doc.values() if len(ids) >= 2)  # a document with two rows or more
    result = split_rows(rows, by="document", test_fraction=0.4)
    forged = result._replace(train=[rid for rid in sorted(docs) if rid != shared[1]], test=[shared[1]])
    assert no_leak(rows, forged, "document") is False and no_leak(rows, forged, "document_or_assay") is False
    assert no_leak(rows, result, "document") is True
