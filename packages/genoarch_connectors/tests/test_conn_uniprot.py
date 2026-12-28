"""UniProt adapters (entry by accession, search by gene symbol). Fixtures are SYNTHETIC."""

from __future__ import annotations

import json

import pytest
from conn_helpers import FIXTURE_PARAMS, RETRIEVED_AT, fixed_clock, fixture_by_id, replay_all
from genoarch_connectors import UniProtEntry, UniProtSearch, fetch
from genoarch_connectors.adapters.alphafold_server import SequenceSource
from genoarch_connectors.adapters.uniprot import FIELDS, UNIPROT_POLICY, UniProtRecord
from genoarch_connectors.errors import EgressRefusedError, InvalidArgumentError, NotFoundError, ParseError, UpstreamUnavailableError
from genoarch_connectors.fixtures_io import SYNTHETIC
from genoarch_connectors.wire import Response, request_key

ENTRY, SEARCH = UniProtEntry(), UniProtSearch()


def parse(adapter, request, body: object, status: int = 200):
    raw = body if isinstance(body, bytes) else json.dumps(body).encode()
    return adapter.parse_response(request, Response(status, (), raw), retrieved_at=RETRIEVED_AT)


def test_an_entry_request_puts_the_accession_in_the_path() -> None:
    request = ENTRY.build_request(accession="P35555")
    assert request.url == "https://rest.uniprot.org/uniprotkb/P35555.json" and request.params == ()
    with_fields = ENTRY.build_request(accession="P35555", fields=["accession", "sequence"])
    assert dict(with_fields.params) == {"fields": "accession,sequence"}


@pytest.mark.parametrize("accession", ["p35555", "P3555", "../x", "P35555/features", "", None])
def test_an_accession_that_could_change_the_path_is_refused(accession: object) -> None:
    with pytest.raises(EgressRefusedError):
        ENTRY.build_request(accession=accession)  # type: ignore[arg-type]


@pytest.mark.parametrize("fields", [[], "accession", ["accession", "organism_name"], ["sequence;drop"]])
def test_the_field_list_is_limited_to_the_allow_list(fields: object) -> None:
    with pytest.raises(InvalidArgumentError):
        ENTRY.build_request(accession="P35555", fields=fields)  # type: ignore[arg-type]
    with pytest.raises(InvalidArgumentError):
        SEARCH.build_request(gene_symbol="FBN1", fields=fields)  # type: ignore[arg-type]


def test_the_allow_list_is_the_one_in_the_plan_plus_natural_variants() -> None:
    assert FIELDS == ("accession", "sequence", "ft_binding", "ft_act_site", "ft_domain", "ft_region", "ft_variant")


def test_a_search_is_fixed_to_human_and_to_one_gene_symbol() -> None:
    request = SEARCH.build_request(gene_symbol="FBN1", size=5, fields=["accession", "ft_domain"])
    assert request.url == "https://rest.uniprot.org/uniprotkb/search"
    assert dict(request.params) == {"query": "gene:FBN1 AND organism_id:9606", "size": "5", "fields": "accession,ft_domain"}


@pytest.mark.parametrize("symbol", ["FBN1 OR gene:TP53", "FBN1)", "a:b", "FBN1\nx", ""])
def test_a_search_symbol_cannot_add_query_syntax(symbol: str) -> None:
    with pytest.raises(EgressRefusedError):
        SEARCH.build_request(gene_symbol=symbol)


@pytest.mark.parametrize("size", [0, 101, True, "5", None])
def test_search_size_is_bounded(size: object) -> None:
    with pytest.raises(InvalidArgumentError):
        SEARCH.build_request(gene_symbol="FBN1", size=size)  # type: ignore[arg-type]


def test_requests_for_the_fixtures_have_the_fixtures_keys() -> None:
    assert request_key(ENTRY.build_request(**FIXTURE_PARAMS["uniprot_entry_a0syn1"])) == fixture_by_id("uniprot_entry_a0syn1").key
    assert request_key(SEARCH.build_request(**FIXTURE_PARAMS["uniprot_search_gene_a"])) == fixture_by_id("uniprot_search_gene_a").key


def test_the_synthetic_entry_parses() -> None:
    result = fetch(ENTRY, replay_all(), clock=fixed_clock, **FIXTURE_PARAMS["uniprot_entry_a0syn1"])
    record = result.record
    assert (record.accession, record.entry_name, record.gene_names, record.organism_id) == ("A0SYN1", "GENEA_SYNTH", ("GENE_A",), 9606)
    assert record.sequence_length == 55 and record.sequence is not None and len(record.sequence) == 55
    assert [(f.type, f.start, f.end, f.description) for f in record.features] == [("Domain", 3, 12, "Synthetic domain A")]
    assert (result.source, result.licence_class, result.origin, result.returned_count) == ("UniProt REST", "B", "replay:SYNTHETIC", 1)


def test_the_synthetic_search_parses_and_reports_a_page_that_is_not_full() -> None:
    result = fetch(SEARCH, replay_all(), clock=fixed_clock, **FIXTURE_PARAMS["uniprot_search_gene_a"])
    assert result.returned_count == 1 and result.truncated is False and result.total_count is None
    assert result.records[0].sequence is None and [f.type for f in result.records[0].features] == ["Domain", "Natural variant"]


def test_a_full_search_page_is_marked_truncated_because_the_total_is_not_read() -> None:
    body = {"results": [{"primaryAccession": "P11111"}, {"primaryAccession": "P22222"}]}
    assert parse(SEARCH, SEARCH.build_request(gene_symbol="FBN1", size=2), body).truncated is True
    assert parse(SEARCH, SEARCH.build_request(gene_symbol="FBN1", size=3), body).truncated is False


def test_an_empty_search_has_no_records_and_is_not_truncated() -> None:
    result = parse(SEARCH, SEARCH.build_request(gene_symbol="FBN1"), {"results": []})
    assert (result.records, result.returned_count, result.truncated) == ((), 0, False)


@pytest.mark.parametrize("body", [{}, {"primaryAccession": ""}, [], "x"], ids=["empty", "blank-accession", "array", "string"])
def test_an_entry_without_a_primary_accession_is_a_parse_error(body: object) -> None:
    with pytest.raises(ParseError):
        parse(ENTRY, ENTRY.build_request(accession="P35555"), body)


@pytest.mark.parametrize(
    "body", [{}, {"results": {}}, {"results": [{}]}, {"results": ["x"]}], ids=["no-results", "results-object", "empty-entry", "entry-string"]
)
def test_a_search_with_a_malformed_results_list_is_a_parse_error(body: object) -> None:
    with pytest.raises(ParseError):
        parse(SEARCH, SEARCH.build_request(gene_symbol="FBN1"), body)


def test_a_feature_without_a_position_keeps_none_for_it() -> None:
    record = parse(
        ENTRY, ENTRY.build_request(accession="P35555"), {"primaryAccession": "P35555", "features": [{"type": "Region", "location": {}}, "junk"]}
    ).record
    assert [(f.type, f.start, f.end) for f in record.features] == [("Region", None, None)]


@pytest.mark.parametrize(("status", "error"), [(404, NotFoundError), (429, UpstreamUnavailableError), (500, UpstreamUnavailableError)])
def test_failed_statuses_are_typed(status: int, error: type) -> None:
    with pytest.raises(error):
        parse(ENTRY, ENTRY.build_request(accession="P35555"), b"", status=status)


def test_a_record_satisfies_the_sequence_source_protocol_used_by_the_alphafold_preparer() -> None:
    record = UniProtRecord("A0SYN1", "E", (), 9606, "MKV", 3, ())
    source: SequenceSource = record
    assert (source.accession, source.sequence) == ("A0SYN1", "MKV")


def test_the_policy_names_the_licence_the_fixture_kind_and_what_is_unverified() -> None:
    assert UNIPROT_POLICY.licence_class == "B" and "CC BY 4.0" in UNIPROT_POLICY.terms_note and UNIPROT_POLICY.min_interval_s == 0.5
    assert UniProtEntry.fixture_kind == UniProtSearch.fixture_kind == SYNTHETIC
    assert any("response key" in item for item in UNIPROT_POLICY.unverified)
