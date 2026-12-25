"""VER23-026: a store fixture with a missing key or a wrong type is a `StoreError` that names the rule (never a KeyError or an AttributeError, never the data),
and a build in which no case keeps a usable term is refused instead of returning an empty pinned index. Every record here is SYNTHETIC."""

import copy

import pytest
from genoarch_casebook import IcTable
from genoarch_svcnv_ext import build_corpus, read_store_cases
from genoarch_svcnv_ext.corpus_store import StoreError
from genoarch_svcnv_ext.fixtures import read_json

ADVICE = "start treatment with drug X at 5 mg daily"  # text that must never be echoed back


@pytest.fixture(scope="module")
def store():
    return read_json("store_cases.synthetic.json")


def _with_first_case(store, case):
    return {**store, "cases": [case] + copy.deepcopy(store["cases"][1:])}


def _build(data):
    return build_corpus(data, ontology=IcTable(data["ontology"]), floor=data["floor"])


@pytest.mark.parametrize("key", ["store_case_id", "publication", "disease"])
def test_a_case_without_a_required_key_is_a_store_error_naming_the_rule(store, key):
    case = {k: v for k, v in store["cases"][0].items() if k != key}
    with pytest.raises(StoreError) as caught:
        read_store_cases(_with_first_case(store, case))
    assert key in str(caught.value)


@pytest.mark.parametrize("key", ["release_tag", "released_at", "date_quality"])
def test_a_store_without_a_release_field_is_a_store_error(store, key):
    with pytest.raises(StoreError) as caught:
        read_store_cases({k: v for k, v in store.items() if k != key})
    assert key in str(caught.value)


def _case(store, **changes):
    case = copy.deepcopy(store["cases"][0])
    case.update(changes)
    return case


WRONG_TYPES = {
    "case is text": lambda store: ADVICE,
    "case is a list": lambda store: [ADVICE],
    "store_case_id is a number": lambda store: _case(store, store_case_id=7),
    "publication is text": lambda store: _case(store, publication=ADVICE),
    "publication lacks the id": lambda store: _case(store, publication={"id_type": "SYNTHETIC_PUB"}),
    "publication id_type is a list": lambda store: _case(store, publication={"id_type": [ADVICE], "id": "x"}),
    "disease is text": lambda store: _case(store, disease=ADVICE),
    "features is text": lambda store: _case(store, phenotypic_features=ADVICE),
    "feature is not an object": lambda store: _case(store, phenotypic_features=[ADVICE]),
    "feature lacks a term": lambda store: _case(store, phenotypic_features=[{"excluded": False}]),
    "genes is text": lambda store: _case(store, genes=ADVICE),
    "genes holds a number": lambda store: _case(store, genes=[3]),
}


@pytest.mark.parametrize("name", sorted(WRONG_TYPES))
def test_a_wrong_type_is_a_store_error_that_does_not_echo_the_value(store, name):
    with pytest.raises(StoreError) as caught:
        read_store_cases(_with_first_case(store, WRONG_TYPES[name](store)))
    assert ADVICE not in str(caught.value) and str(caught.value).strip()


def test_a_store_where_no_case_keeps_a_usable_term_is_refused_at_the_build(store):
    unusable = copy.deepcopy(store)
    for case in unusable["cases"]:
        case["phenotypic_features"] = [{"term": "NOT:IN:ONTOLOGY", "excluded": False}]
    read_store_cases(unusable)  # the file itself is well formed
    with pytest.raises(StoreError) as caught:
        _build(unusable)
    assert "usable term" in str(caught.value)


def test_one_usable_case_keeps_the_build_alive_and_the_shipped_fixture_still_builds(store):
    mixed = copy.deepcopy(store)
    for case in mixed["cases"][1:]:
        case["phenotypic_features"] = [{"term": "NOT:IN:ONTOLOGY", "excluded": False}]
    assert _build(mixed).report.n_cases == 1
    shipped = _build(store).report  # one of its three cases has no usable term on purpose
    assert shipped.n_cases == shipped.n_rows - shipped.n_without_usable_term and shipped.n_cases > 0
