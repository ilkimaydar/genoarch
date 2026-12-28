"""NCBI E-utilities adapters: request building (tool, no email, secret key), parsing of recorded PubMed and ClinVar responses, error shapes."""

from __future__ import annotations

import json

import pytest
from conn_helpers import FIXTURE_PARAMS, RETRIEVED_AT, fixed_clock, fixture_by_id, replay_all
from genoarch_connectors import NcbiEFetch, NcbiESearch, NcbiESummary, fetch
from genoarch_connectors.adapters.ncbi import CLINVAR_POLICY, PUBMED_POLICY, ncbi_date
from genoarch_connectors.errors import EgressRefusedError, InvalidArgumentError, NotFoundError, ParseError, UpstreamError, UpstreamUnavailableError
from genoarch_connectors.hosts import NCBI_TOOL
from genoarch_connectors.wire import Response, build_url, request_key

ESEARCH, ESUMMARY, EFETCH = NcbiESearch(), NcbiESummary(), NcbiEFetch()
API_KEY = "abcDEF123456xyz"


def run(adapter, fixture_id: str):
    return fetch(adapter, replay_all(), clock=fixed_clock, **FIXTURE_PARAMS[fixture_id])


def parse(adapter, request, body: object, status: int = 200):
    raw = body if isinstance(body, bytes) else json.dumps(body).encode()
    return adapter.parse_response(request, Response(status, (), raw), retrieved_at=RETRIEVED_AT)


# ----- building ---------------------------------------------------------------------------------------------------------


def test_esearch_sends_the_tool_name_and_never_an_email() -> None:
    request = ESEARCH.build_request(db="pubmed", term="FBN1 AND aortic", retmax=3)
    params = dict(request.params)
    assert params == {"db": "pubmed", "term": "FBN1 AND aortic", "retmode": "json", "retmax": "3", "retstart": "0", "tool": "udp-research"}
    assert NCBI_TOOL == "udp-research" and "email" not in params and "mailto" not in build_url(request)
    assert request.url == "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi" and request.header("accept") == "application/json"


def test_esummary_and_efetch_requests() -> None:
    summary = ESUMMARY.build_request(db="clinvar", ids=["5049046", "5048645"])
    assert dict(summary.params) == {"db": "clinvar", "id": "5049046,5048645", "retmode": "json", "tool": "udp-research"}
    fetch_request = EFETCH.build_request(db="pubmed", ids=["43163207"])
    assert dict(fetch_request.params) == {"db": "pubmed", "id": "43163207", "retmode": "xml", "tool": "udp-research"}
    assert fetch_request.header("accept") == "application/xml"


def test_an_api_key_travels_as_a_secret_and_is_not_part_of_the_key_or_the_public_params() -> None:
    plain = ESEARCH.build_request(db="pubmed", term="FBN1")
    keyed = ESEARCH.build_request(db="pubmed", term="FBN1", api_key=API_KEY)
    assert keyed.secret_params == (("api_key", API_KEY),) and request_key(keyed) == request_key(plain)
    assert API_KEY not in repr(keyed) and API_KEY not in str(keyed.params)
    assert build_url(keyed).endswith("&api_key=" + API_KEY) and API_KEY not in build_url(keyed, include_secrets=False)


@pytest.mark.parametrize("db", ["nucleotide", "", None, "PubMed"])
def test_only_pubmed_and_clinvar_are_databases(db: object) -> None:
    with pytest.raises(InvalidArgumentError, match="pubmed, clinvar"):
        ESEARCH.build_request(db=db, term="FBN1")  # type: ignore[arg-type]


@pytest.mark.parametrize("retmax", [0, 1001, True, "20", None])
def test_retmax_is_bounded(retmax: object) -> None:
    with pytest.raises(InvalidArgumentError):
        ESEARCH.build_request(db="pubmed", term="FBN1", retmax=retmax)  # type: ignore[arg-type]


@pytest.mark.parametrize("retstart", [-1, True, "0", 1_000_001])
def test_retstart_is_a_bounded_non_negative_integer(retstart: object) -> None:
    with pytest.raises(InvalidArgumentError, match="retstart"):
        ESEARCH.build_request(db="pubmed", term="FBN1", retstart=retstart)  # type: ignore[arg-type]


def test_a_variant_term_needs_the_gate_flag() -> None:
    with pytest.raises(EgressRefusedError):
        ESEARCH.build_request(db="clinvar", term="NM_000138.5:c.8038A>G")
    assert ESEARCH.build_request(db="clinvar", term="NM_000138.5:c.8038A>G", egress_gate_passed=True).params[1][1] == "NM_000138.5:c.8038A>G"


def test_a_phenotype_id_in_a_term_is_always_refused() -> None:
    with pytest.raises(EgressRefusedError):
        ESEARCH.build_request(db="pubmed", term="FBN1 HP:0001250", egress_gate_passed=True)


@pytest.mark.parametrize(
    "ids", [[], "123", ["abc"], ["0"], [None], list(map(str, range(1, 202)))], ids=["empty", "string", "letters", "zero", "none", "201-ids"]
)
def test_ids_must_be_one_to_200_numeric_uids(ids: object) -> None:
    with pytest.raises(EgressRefusedError):
        ESUMMARY.build_request(db="pubmed", ids=ids)  # type: ignore[arg-type]
    with pytest.raises(EgressRefusedError):
        EFETCH.build_request(db="pubmed", ids=ids)  # type: ignore[arg-type]


@pytest.mark.parametrize("key", ["short", "has space", "x" * 129, "bad;key-12345", "", 123456789])
def test_a_malformed_api_key_is_refused_without_echoing_it(key: object) -> None:
    with pytest.raises(InvalidArgumentError) as raised:
        ESEARCH.build_request(db="pubmed", term="FBN1", api_key=key)  # type: ignore[arg-type]
    assert "has space" not in str(raised.value) and "bad;key" not in str(raised.value)


def test_efetch_is_built_for_pubmed_only() -> None:
    with pytest.raises(InvalidArgumentError, match="not built"):
        EFETCH.build_request(db="clinvar", ids=["5049046"])
    with pytest.raises(InvalidArgumentError):
        EFETCH.build_request(db="nucleotide", ids=["1"])


@pytest.mark.parametrize("fixture_id", [name for name in FIXTURE_PARAMS if name.startswith("ncbi_")])
def test_the_request_built_for_each_recorded_fixture_has_that_fixtures_key(fixture_id: str) -> None:
    adapter = {"esearch": ESEARCH, "esummary": ESUMMARY, "efetch": EFETCH}[fixture_id.split("_")[1]]
    assert request_key(adapter.build_request(**FIXTURE_PARAMS[fixture_id])) == fixture_by_id(fixture_id).key


# ----- esearch parsing -------------------------------------------------------------------------------------------------------


def test_a_recorded_pubmed_esearch_gives_ids_count_and_the_services_own_translation() -> None:
    result = run(ESEARCH, "ncbi_esearch_pubmed_fbn1_aortic")
    assert result.ids == ("43163207", "43139897", "43085943") and (result.total_count, result.returned_count, result.truncated) == (946, 3, True)
    assert result.db == "pubmed" and result.retstart == 0 and result.warnings == ()
    assert result.query_translation.startswith('("fibrillin 1"[Supplementary Concept]')
    assert result.source == "NCBI E-utilities: PubMed" and result.licence_class == "B" and result.origin == "replay:RECORDED:2026-12-23"


def test_a_recorded_clinvar_esearch_uses_the_clinvar_policy() -> None:
    result = run(ESEARCH, "ncbi_esearch_clinvar_fbn1_gene")
    assert result.ids == ("5049046", "5048645", "5048528") and result.total_count == 9827 and result.query_translation == "FBN1[gene]"
    assert result.source == "NCBI E-utilities: ClinVar" and result.terms_note == CLINVAR_POLICY.terms_note and "diagnostic" in result.terms_note


def test_a_recorded_empty_esearch_carries_the_services_warning() -> None:
    result = run(ESEARCH, "ncbi_esearch_pubmed_zero_hits")
    assert (result.ids, result.total_count, result.truncated, result.warnings) == ((), 0, False, ("No items found.",))


def test_the_count_may_arrive_as_a_string_or_a_number() -> None:
    request = ESEARCH.build_request(db="pubmed", term="x")
    for count in ("5", 5):
        assert parse(ESEARCH, request, {"esearchresult": {"count": count, "idlist": ["1"]}}).total_count == 5


@pytest.mark.parametrize(
    "body",
    [
        b"nope",
        b"[]",
        {"esearchresult": []},
        {"esearchresult": {"idlist": []}},
        {"esearchresult": {"count": "x", "idlist": []}},
        {"esearchresult": {"count": "1"}},
        {"other": 1},
    ],
    ids=["not-json", "array", "wrong-type", "no-count", "bad-count", "no-idlist", "no-esearchresult"],
)
def test_a_malformed_esearch_body_is_a_parse_error(body: object) -> None:
    with pytest.raises(ParseError):
        parse(ESEARCH, ESEARCH.build_request(db="pubmed", term="x"), body)


def test_an_error_object_in_a_200_body_is_upstream_unavailable_and_is_not_echoed() -> None:
    body = {"error": "API rate limit exceeded", "api-key": "203.0.113.5", "count": "11"}
    with pytest.raises(UpstreamUnavailableError) as raised:
        parse(ESEARCH, ESEARCH.build_request(db="pubmed", term="x"), body)
    assert "203.0.113.5" not in str(raised.value) and "rate limit" not in str(raised.value)
    assert raised.value.source == "NCBI E-utilities: PubMed"


def test_an_error_field_inside_esearchresult_is_an_upstream_error() -> None:
    with pytest.raises(UpstreamError) as raised:
        parse(ESEARCH, ESEARCH.build_request(db="pubmed", term="x"), {"esearchresult": {"ERROR": "Invalid db name specified: zzz"}})
    assert "zzz" not in str(raised.value)


@pytest.mark.parametrize(("status", "error"), [(404, NotFoundError), (429, UpstreamUnavailableError), (502, UpstreamUnavailableError), (400, UpstreamError)])
def test_failed_statuses_name_the_database_that_was_asked(status: int, error: type) -> None:
    with pytest.raises(error) as raised:
        parse(ESEARCH, ESEARCH.build_request(db="clinvar", term="x"), b"", status=status)
    assert raised.value.source == "NCBI E-utilities: ClinVar"


# ----- esummary parsing ------------------------------------------------------------------------------------------------------


def test_recorded_pubmed_summaries_parse_into_records() -> None:
    result = run(ESUMMARY, "ncbi_esummary_pubmed_3")
    assert (result.db, result.returned_count, result.total_count, result.missing_ids) == ("pubmed", 3, 3, ())
    first = result.records[0]
    assert first.uid == "43163207" and first.doi == "10.1093/narmme/ugag049" and first.pmcid == "PMC13848477"
    assert first.source == "NAR Mol Med" and first.full_journal_name == "NAR molecular medicine" and first.pubdate == "2026 Oct"
    assert (first.volume, first.issue, first.pages, first.languages, first.pub_types) == ("3", "4", "ugag049", ("eng",), ("Journal Article",))
    assert first.has_abstract is True and first.pmc_ref_count == 67 and first.retracted is False and len(first.authors) == 22


def test_an_unknown_id_is_reported_as_missing_and_not_as_a_record() -> None:
    result = run(ESUMMARY, "ncbi_esummary_pubmed_unknown_id")
    assert (result.records, result.missing_ids, result.returned_count, result.total_count) == ((), ("999999999",), 0, 1)


def test_recorded_clinvar_summaries_parse_into_assertions_with_their_submission_ids() -> None:
    result = run(ESUMMARY, "ncbi_esummary_clinvar_3")
    assert result.source == "NCBI E-utilities: ClinVar" and result.returned_count == 3
    first = result.records[0]
    assert (first.uid, first.accession_version, first.variant_type, first.genes) == ("5049046", "VCV005049046.1", "Deletion", ("FBN1",))
    assert (first.cdna_change, first.protein_change, first.canonical_spdi) == ("c.6564del", "F2188fs", "NC_000015.10:48434645:AAAA:AAA")
    assert (first.grch38_chr, first.grch38_start, first.grch38_stop) == ("15", 48434646, 48434646)
    assert (first.germline_classification, first.germline_review_status, first.germline_last_evaluated) == (
        "Likely pathogenic",
        "no assertion criteria provided",
        "2023-01-23",
    )
    assert first.traits == ("Intellectual disability",) and first.scv_ids == ("SCV008161835",) and first.rcv_ids == ("RCV007142569",)
    assert first.molecular_consequences == ("frameshift variant",)


def test_a_retracted_pubmed_summary_is_flagged() -> None:
    body = {"result": {"uids": ["1"], "1": {"uid": "1", "title": "T", "pubtype": ["Journal Article", "Retracted Publication"]}}}
    assert parse(ESUMMARY, ESUMMARY.build_request(db="pubmed", ids=["1"]), body).records[0].retracted is True


def test_a_summary_with_sparse_fields_parses_with_empty_defaults() -> None:
    body = {"result": {"uids": ["7"], "7": {"uid": "7"}}}
    (record,) = parse(ESUMMARY, ESUMMARY.build_request(db="clinvar", ids=["7"]), body).records
    assert (record.uid, record.title, record.genes, record.traits, record.grch38_chr, record.grch38_start, record.germline_last_evaluated) == (
        "7",
        "",
        (),
        (),
        None,
        None,
        None,
    )


@pytest.mark.parametrize(
    "body",
    [b"nope", {"result": []}, {"result": {"uids": "1"}}, {"x": 1}, {"result": {"1": {}}}],
    ids=["not-json", "wrong-type", "uids-not-list", "no-result", "no-uids"],
)
def test_a_malformed_summary_body_is_a_parse_error(body: object) -> None:
    with pytest.raises(ParseError):
        parse(ESUMMARY, ESUMMARY.build_request(db="pubmed", ids=["1"]), body)


def test_a_summary_error_object_in_the_body_is_upstream_unavailable() -> None:
    with pytest.raises(UpstreamUnavailableError):
        parse(ESUMMARY, ESUMMARY.build_request(db="pubmed", ids=["1"]), {"error": "Too many requests"})


# ----- efetch parsing --------------------------------------------------------------------------------------------------------


def test_recorded_pubmed_xml_parses_and_keeps_only_the_presence_of_an_abstract() -> None:
    result = run(EFETCH, "ncbi_efetch_pubmed_2_xml")
    assert (result.db, result.returned_count, result.total_count) == ("pubmed", 2, 2)
    first = result.articles[0]
    assert (first.pmid, first.pub_year, first.pub_month, first.journal_abbreviation) == ("43163207", 2026, "Oct", "NAR Mol Med")
    assert first.doi == "10.1093/narmme/ugag049" and first.pmcid == "PMC13848477" and first.languages == ("eng",)
    assert first.has_abstract is True and first.retracted is False and first.authors[0] == "Carati F" and len(first.authors) == 22


def test_efetch_refuses_entity_declarations_and_bad_xml() -> None:
    request = EFETCH.build_request(db="pubmed", ids=["1"])
    bomb = b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><PubmedArticleSet>&a;</PubmedArticleSet>'
    with pytest.raises(ParseError, match="entity"):
        parse(EFETCH, request, bomb)
    with pytest.raises(ParseError, match="well-formed"):
        parse(EFETCH, request, b"<PubmedArticleSet><oops>")
    with pytest.raises(ParseError, match="PubmedArticleSet"):
        parse(EFETCH, request, b"<Other/>")


def test_an_article_without_a_pmid_or_citation_is_a_parse_error() -> None:
    request = EFETCH.build_request(db="pubmed", ids=["1"])
    with pytest.raises(ParseError):
        parse(EFETCH, request, b"<PubmedArticleSet><PubmedArticle/></PubmedArticleSet>")
    with pytest.raises(ParseError, match="PMID"):
        parse(EFETCH, request, b"<PubmedArticleSet><PubmedArticle><MedlineCitation><Article/></MedlineCitation></PubmedArticle></PubmedArticleSet>")


def test_a_collective_author_name_and_a_retraction_are_read() -> None:
    xml = (
        b"<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>5</PMID><Article><ArticleTitle>T <i>x</i> y</ArticleTitle>"
        b"<AuthorList><Author><CollectiveName>The Study Group</CollectiveName></Author>"
        b"<Author><LastName>Doe</LastName><Initials>J</Initials></Author></AuthorList>"
        b"<PublicationTypeList><PublicationType>Retracted Publication</PublicationType></PublicationTypeList>"
        b"</Article></MedlineCitation></PubmedArticle></PubmedArticleSet>"
    )
    (article,) = parse(EFETCH, EFETCH.build_request(db="pubmed", ids=["5"]), xml).articles
    assert article.authors == ("The Study Group", "Doe J") and article.retracted is True and article.title == "T x y" and article.has_abstract is False


def test_efetch_failed_status_is_typed() -> None:
    with pytest.raises(UpstreamUnavailableError):
        parse(EFETCH, EFETCH.build_request(db="pubmed", ids=["1"]), b"", status=503)


# ----- provenance ------------------------------------------------------------------------------------------------------------


def test_a_keyed_request_leaves_no_trace_of_the_key_in_the_result() -> None:
    request = ESEARCH.build_request(db="pubmed", term="FBN1 AND aortic", retmax=3, api_key=API_KEY)
    body = fixture_by_id("ncbi_esearch_pubmed_fbn1_aortic").response.body
    result = ESEARCH.parse_response(request, Response(200, (), body), retrieved_at=RETRIEVED_AT)
    assert API_KEY not in repr(result) and "api_key" not in result.query
    assert result.request_key == fixture_by_id("ncbi_esearch_pubmed_fbn1_aortic").key


def test_policy_notes_say_what_is_unverified_about_the_missing_email() -> None:
    for policy in (PUBMED_POLICY, CLINVAR_POLICY):
        assert any("email" in item for item in policy.unverified)
        assert "no email" in policy.auth_note.lower() and policy.min_interval_s == 0.5 and policy.host == "eutils.ncbi.nlm.nih.gov"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("2023/01/23 00:00", "2023-01-23"),
        ("2023/01/23", "2023-01-23"),
        ("1/01/01 00:00", None),
        ("", None),
        (None, None),
        ("23 Jan 2023", None),
        (20230123, None),
    ],
)
def test_ncbi_dates_become_iso_dates_and_the_empty_marker_becomes_none(value: object, expected: str | None) -> None:
    assert ncbi_date(value) == expected
