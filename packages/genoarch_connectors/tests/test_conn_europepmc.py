"""Europe PMC search adapter: request building, parsing of recorded pages, and every failure shape."""

from __future__ import annotations

import dataclasses
import json

import pytest
from conn_helpers import FIXTURE_PARAMS, RETRIEVED_AT, fixed_clock, fixture_by_id, replay_all
from genoarch_connectors import EuropePmcSearch, fetch
from genoarch_connectors.adapters.europepmc import EUROPE_PMC_POLICY, EuropePmcRecord
from genoarch_connectors.errors import EgressRefusedError, InvalidArgumentError, NotFoundError, ParseError, UpstreamError, UpstreamUnavailableError
from genoarch_connectors.fixtures_io import RECORDED
from genoarch_connectors.wire import Response, request_key

ADAPTER = EuropePmcSearch()
PAGE1 = FIXTURE_PARAMS["europepmc_search_lite_fbn1_page1"]


def parse_body(body: object, *, status: int = 200, headers: tuple = (), **params):
    request = ADAPTER.build_request(**{"query": "FBN1", **params})
    raw = body if isinstance(body, bytes) else json.dumps(body).encode()
    return ADAPTER.parse_response(request, Response(status, headers, raw), retrieved_at=RETRIEVED_AT)


def page(records: list[dict], hit_count: int | None = None, cursor: str | None = "AoNEXT==") -> dict:
    body: dict = {"version": "6.9", "hitCount": len(records) if hit_count is None else hit_count, "resultList": {"result": records}}
    if cursor is not None:
        body["nextCursorMark"] = cursor
    return body


def item(**overrides) -> dict:
    base = {"id": "1", "source": "MED", "pmid": "1", "title": " A title. ", "authorString": "Doe J.", "journalTitle": "J Test", "pubYear": "2025"}
    base.update(overrides)
    return base


# ----- building ---------------------------------------------------------------------------------------------------------


def test_the_default_request_is_a_json_get_with_a_cursor_for_page_one() -> None:
    request = ADAPTER.build_request(query='"FBN1" AND SRC:MED')
    assert request.method == "GET" and request.url == "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
    assert dict(request.params) == {"query": '"FBN1" AND SRC:MED', "format": "json", "pageSize": "25", "resultType": "lite", "cursorMark": "*"}
    assert request.header("accept") == "application/json" and request.body is None and request.secret_params == ()


@pytest.mark.parametrize("fixture_id", [name for name in FIXTURE_PARAMS if name.startswith("europepmc_")])
def test_the_request_built_for_a_recorded_page_has_the_recorded_fixtures_key(fixture_id: str) -> None:
    assert request_key(ADAPTER.build_request(**FIXTURE_PARAMS[fixture_id])) == fixture_by_id(fixture_id).key


@pytest.mark.parametrize("page_size", [0, 101, -1, True, "25", None])
def test_page_size_must_be_between_1_and_100(page_size: object) -> None:
    with pytest.raises(InvalidArgumentError):
        ADAPTER.build_request(query="FBN1", page_size=page_size)  # type: ignore[arg-type]


@pytest.mark.parametrize("result_type", ["full", "idlist", "", None, "LITE"])
def test_result_type_is_lite_or_core(result_type: object) -> None:
    with pytest.raises(InvalidArgumentError, match="lite, core"):
        ADAPTER.build_request(query="FBN1", result_type=result_type)  # type: ignore[arg-type]


@pytest.mark.parametrize("cursor", ["", "a b", "x" * 201, None])
def test_the_cursor_must_be_the_first_page_marker_or_a_token(cursor: object) -> None:
    with pytest.raises(InvalidArgumentError):
        ADAPTER.build_request(query="FBN1", cursor_mark=cursor)  # type: ignore[arg-type]


@pytest.mark.parametrize("query", ["", "HP:0001250 seizure", "c.8038A>G", "rs113993960", "https://example.org"])
def test_queries_with_phenotype_ids_variants_or_urls_are_refused(query: str) -> None:
    with pytest.raises(EgressRefusedError):
        ADAPTER.build_request(query=query)


def test_a_variant_query_needs_the_gate_flag_to_be_exactly_true() -> None:
    with pytest.raises(EgressRefusedError):
        ADAPTER.build_request(query="c.8038A>G", egress_gate_passed="yes")  # type: ignore[arg-type]
    assert ADAPTER.build_request(query="c.8038A>G", egress_gate_passed=True).params[0] == ("query", "c.8038A>G")


# ----- parsing recorded pages -----------------------------------------------------------------------------------------------


def test_a_recorded_lite_page_parses_into_records_with_a_cursor() -> None:
    result = fetch(ADAPTER, replay_all(), clock=fixed_clock, **PAGE1)
    assert (result.returned_count, result.total_count, result.truncated, result.release, result.result_type) == (3, 10566, True, "6.9", "lite")
    assert result.next_cursor_mark == "AoIIQG17iCg1Njg5NDk0Nw=="
    first = result.records[0]
    assert (first.source, first.id, first.pmid, first.pmcid) == ("MED", "43158028", "43158028", "PMC13849520")
    assert first.journal == "Mol Genet Genomic Med" and first.pub_year == 2026 and first.is_open_access is True
    assert first.pub_types == ("research-article", "journal article", "case reports")
    assert result.origin == "replay:RECORDED:2026-12-23" and result.retrieved_at == RETRIEVED_AT


def test_the_second_recorded_page_follows_the_first_by_its_cursor() -> None:
    first = fetch(ADAPTER, replay_all(), clock=fixed_clock, **PAGE1)
    second = fetch(ADAPTER, replay_all(), clock=fixed_clock, **{**PAGE1, "cursor_mark": first.next_cursor_mark})
    assert second.returned_count == 3 and second.total_count == first.total_count
    assert not {r.id for r in first.records} & {r.id for r in second.records}
    assert second.next_cursor_mark != first.next_cursor_mark


def test_a_recorded_core_page_reads_the_journal_the_types_and_the_per_article_licence() -> None:
    result = fetch(ADAPTER, replay_all(), clock=fixed_clock, **FIXTURE_PARAMS["europepmc_search_core_fbn1"])
    first, second = result.records
    assert first.journal == "Molecular genetics & genomic medicine" and first.licence == "cc by-nc" and first.text_licence_class == "D"
    assert first.pub_types == ("research-article", "Journal Article", "Case Reports")
    assert second.licence is None and second.text_licence_class == "D" and second.is_open_access is False
    assert result.result_type == "core"


def test_a_recorded_empty_result_has_no_records_and_no_cursor() -> None:
    result = fetch(ADAPTER, replay_all(), clock=fixed_clock, **FIXTURE_PARAMS["europepmc_search_lite_zero_hits"])
    assert (result.returned_count, result.total_count, result.truncated, result.records, result.next_cursor_mark) == (0, 0, False, (), None)


def test_every_recorded_europe_pmc_fixture_has_the_recorded_kind() -> None:
    assert EuropePmcSearch.fixture_kind == RECORDED


def test_a_record_holds_no_abstract_affiliation_author_id_or_full_text_field() -> None:
    names = {f.name for f in dataclasses.fields(EuropePmcRecord)}
    assert not {n for n in names if any(word in n for word in ("abstract", "affil", "orcid", "author_id", "full_text", "fulltext"))}
    assert "author_string" in names


def test_the_envelope_repeats_the_policy_notes_the_endpoint_and_the_request_key() -> None:
    result = fetch(ADAPTER, replay_all(), clock=fixed_clock, **PAGE1)
    assert (result.source, result.endpoint) == ("Europe PMC REST", "europepmc.search")
    assert result.terms_note == EUROPE_PMC_POLICY.terms_note and result.licence_note == EUROPE_PMC_POLICY.licence_note
    assert result.licence_class == "B" and result.licence_taint is None
    assert result.request_key == request_key(ADAPTER.build_request(**PAGE1))
    assert result.query == "cursorMark=%2A&format=json&pageSize=3&query=%22FBN1%22%20AND%20SRC%3AMED&resultType=lite"


def test_parsing_twice_gives_equal_results() -> None:
    assert fetch(ADAPTER, replay_all(), clock=fixed_clock, **PAGE1) == fetch(ADAPTER, replay_all(), clock=fixed_clock, **PAGE1)


# ----- parsing edge cases -----------------------------------------------------------------------------------------------------


def test_a_short_page_is_the_last_page_and_has_no_cursor() -> None:
    result = parse_body(page([item(), item(id="2")], hit_count=2), page_size=3)
    assert result.next_cursor_mark is None and result.truncated is False


def test_a_full_page_with_more_hits_keeps_the_cursor_and_is_truncated() -> None:
    result = parse_body(page([item(), item(id="2")], hit_count=50), page_size=2)
    assert result.next_cursor_mark == "AoNEXT==" and result.truncated is True and result.total_count == 50


def test_a_retracted_publication_is_flagged() -> None:
    result = parse_body(page([item(pubType="Journal Article; Retracted Publication"), item(id="2")]))
    assert [r.retracted for r in result.records] == [True, False]


def test_missing_optional_fields_become_none_or_empty() -> None:
    (record,) = parse_body(page([{"id": "9", "source": "PPR"}])).records
    assert (record.pmid, record.pmcid, record.doi, record.pub_year, record.is_open_access, record.cited_by_count, record.licence) == (None,) * 7
    assert (record.title, record.journal, record.pub_types, record.retracted) == ("", "", (), False)


def test_a_year_that_is_not_ascii_digits_is_ignored_rather_than_crashing() -> None:
    assert parse_body(page([item(pubYear="²⁰²⁵")])).records[0].pub_year is None
    assert parse_body(page([item(pubYear="20256")])).records[0].pub_year is None


def test_titles_are_stripped_but_otherwise_kept() -> None:
    assert parse_body(page([item(title="  Spaces   inside  ")])).records[0].title == "Spaces   inside"


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (404, NotFoundError),
        (429, UpstreamUnavailableError),
        (500, UpstreamUnavailableError),
        (503, UpstreamUnavailableError),
        (400, UpstreamError),
        (403, UpstreamError),
    ],
)
def test_a_failed_status_is_a_typed_error_and_never_an_empty_result(status: int, error: type) -> None:
    with pytest.raises(error) as raised:
        parse_body(b"anything", status=status)
    assert raised.value.status == status and raised.value.source == "Europe PMC REST"
    assert "://" not in str(raised.value) and "FBN1" not in str(raised.value)


def test_a_429_carries_the_retry_after_seconds() -> None:
    with pytest.raises(UpstreamUnavailableError) as raised:
        parse_body(b"slow down", status=429, headers=(("retry-after", "5"),))
    assert raised.value.retry_after_s == 5.0


@pytest.mark.parametrize(
    "body",
    [
        b"not json",
        b"[]",
        b'{"hitCount": 1}',
        b'{"resultList": {"result": []}}',
        b'{"hitCount": "many", "resultList": {"result": []}}',
        b'{"hitCount": 1, "resultList": {"result": {}}}',
    ],
    ids=["not-json", "array", "no-resultlist", "no-hitcount", "bad-hitcount", "result-not-list"],
)
def test_a_malformed_success_body_is_a_parse_error(body: bytes) -> None:
    with pytest.raises(ParseError):
        parse_body(body)


@pytest.mark.parametrize("bad", [{"source": "MED"}, {"id": "1"}, {"id": "", "source": "MED"}, "text", None])
def test_a_result_item_without_id_and_source_is_a_parse_error(bad: object) -> None:
    with pytest.raises(ParseError):
        parse_body(page([bad]))  # type: ignore[list-item]
