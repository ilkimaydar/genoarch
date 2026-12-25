"""Property tests (hypothesis): invariants that must hold for any input, not just the recorded ones.

Skipped when hypothesis is not installed. Runs are derandomised and keep no example database, so results are repeatable.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import pytest
from conn_helpers import RETRIEVED_AT
from genoarch_connectors import (
    ChemblMechanism,
    ChemblTargetByUniprot,
    EnsemblLookupSymbol,
    EnsemblVepRegion,
    EuropePmcSearch,
    MonarchAssociations,
    MonarchSemsimCompare,
    NcbiEFetch,
    NcbiESearch,
    NcbiESummary,
    OpenTargetsAssociations,
    UniProtEntry,
    UniProtSearch,
)
from genoarch_connectors.adapters.alphafold_server import AMINO_ACIDS, AlphaFoldServerPreparer, NonCommercialAttestation
from genoarch_connectors.adapters.base import as_int, as_str
from genoarch_connectors.egress import (
    looks_like_variant_string,
    require_cursor_mark,
    require_gene_symbol,
    require_search_text,
    require_uniprot_accession,
    vep_region_line,
)
from genoarch_connectors.errors import ConnectorError, EgressRefusedError, InvalidArgumentError, ParseError
from genoarch_connectors.fixtures_io import RECORDED, Fixture, fixture_from_dict, fixture_to_dict, redact_europepmc_json
from genoarch_connectors.refresh import diff_json
from genoarch_connectors.results import content_hash, format_timestamp, licence_class_for_text
from genoarch_connectors.transports import backoff_delay, parse_retry_after
from genoarch_connectors.wire import Response, compact_json_bytes, make_request, query_descriptor, request_key

hypothesis = pytest.importorskip("hypothesis")
given, settings, st = hypothesis.given, hypothesis.settings, hypothesis.strategies

PROFILE = settings(max_examples=60, deadline=None, derandomize=True, database=None, suppress_health_check=list(hypothesis.HealthCheck))

URL = "https://rest.example.test/path"


@dataclass(frozen=True)
class Source:
    """A minimal sequence source for the AlphaFold Server preparer."""

    accession: str
    sequence: str


KEY_NAMES = [
    "results", "hitCount", "resultList", "result", "esearchresult", "count", "idlist", "uids", "id", "data", "target", "associatedDiseases", "rows", "score",
    "disease", "targets", "mechanisms", "items", "total", "primaryAccession", "genes", "geneName", "value", "features", "location", "start", "end",
    "sequence", "organism", "Transcript", "error", "errors", "page_meta", "total_count", "subject", "object", "input", "transcript_consequences",
    "consequence_terms", "colocated_variants", "clin_sig", "pubType", "pubTypeList", "journalInfo", "journal", "authors", "articleids", "attributes",
    "germline_classification", "trait_set", "variation_set", "variation_loc", "supporting_submissions", "mechanism_refs", "max_phase",
]  # fmt: skip

scalars = st.none() | st.booleans() | st.integers(-(10**12), 10**12) | st.floats(allow_nan=False, allow_infinity=False) | st.text(max_size=12)
json_values = st.recursive(
    scalars,
    lambda children: st.lists(children, max_size=4) | st.dictionaries(st.sampled_from(KEY_NAMES) | st.text(max_size=6), children, max_size=6),
    max_leaves=20,
)
pairs = st.lists(st.tuples(st.text(min_size=1, max_size=8), st.text(max_size=12)), max_size=8)


# ----- request keys ------------------------------------------------------------------------------------------------------


@PROFILE
@given(items=pairs, data=st.data())
def test_the_request_key_does_not_depend_on_parameter_order(items: list[tuple[str, str]], data: st.DataObject) -> None:
    shuffled = data.draw(st.permutations(items))
    assert request_key(make_request("GET", URL, params=items)) == request_key(make_request("GET", URL, params=shuffled))


@PROFILE
@given(first=pairs, second=pairs)
def test_different_parameter_sets_give_different_keys(first: list[tuple[str, str]], second: list[tuple[str, str]]) -> None:
    same = sorted(first) == sorted(second)
    assert (request_key(make_request("GET", URL, params=first)) == request_key(make_request("GET", URL, params=second))) == same


@PROFILE
@given(items=pairs, secret=st.text(alphabet="abcdefXYZ0123456789", min_size=12, max_size=30))
def test_a_secret_parameter_never_changes_the_key_and_never_shows_in_the_descriptor_or_repr(items: list[tuple[str, str]], secret: str) -> None:
    plain = make_request("GET", URL, params=items)
    keyed = make_request("GET", URL, params=items, secret_params={"api_key": secret})
    visible = " ".join(f"{k}={v}" for k, v in items)
    hypothesis.assume(secret not in visible)
    assert request_key(plain) == request_key(keyed) and plain == keyed
    assert secret not in query_descriptor(keyed) and secret not in repr(keyed)


# ----- time, hashes, retry values ------------------------------------------------------------------------------------------


@PROFILE
@given(
    moment=st.datetimes(
        min_value=datetime(2000, 1, 1), max_value=datetime(2100, 1, 1), timezones=st.integers(-12 * 60, 14 * 60).map(lambda m: timezone(timedelta(minutes=m)))
    )
)
def test_timestamps_have_a_fixed_shape_and_name_the_same_second_in_utc(moment: datetime) -> None:
    text = format_timestamp(moment)
    assert re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", text)
    assert datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) == moment.astimezone(timezone.utc).replace(microsecond=0)


@PROFILE
@given(first=st.binary(max_size=200), second=st.binary(max_size=200))
def test_the_content_hash_is_deterministic_and_separates_different_bodies(first: bytes, second: bytes) -> None:
    assert content_hash(first) == content_hash(first) and (content_hash(first) == content_hash(second)) == (first == second)


@PROFILE
@given(text=st.one_of(st.none(), st.text(max_size=30)))
def test_the_licence_mapping_is_total_and_never_opens_up_a_restricted_text(text: str | None) -> None:
    result = licence_class_for_text(text)
    assert result in "ABCD"
    lowered = (text or "").lower()
    if re.search(r"cc[ _-]*by[ _-]*n[cd]", lowered):
        assert result == "D"


@PROFILE
@given(value=st.one_of(st.none(), st.text(max_size=40), st.datetimes().map(lambda d: d.strftime("%a, %d %b %Y %H:%M:%S GMT"))))
def test_a_retry_after_value_gives_none_or_a_finite_non_negative_wait(value: str | None) -> None:
    wait = parse_retry_after(value, wall_clock=lambda: 1_700_000_000.0)
    assert wait is None or (math.isfinite(wait) and wait >= 0.0)


@PROFILE
@given(attempt=st.integers(0, 40), cap=st.floats(1.0, 500.0), jitter=st.floats(0.1, 1.0))
def test_backoff_never_decreases_never_exceeds_the_cap_and_jitter_only_shrinks_it(attempt: int, cap: float, jitter: float) -> None:
    now, later = backoff_delay(attempt, cap_s=cap), backoff_delay(attempt + 1, cap_s=cap)
    assert now <= later <= cap
    assert backoff_delay(attempt, cap_s=cap, jitter=lambda: jitter) <= now


# ----- input guards ------------------------------------------------------------------------------------------------------------


@PROFILE
@given(text=st.text(max_size=300))
def test_search_text_is_returned_clean_or_refused_with_the_documented_error(text: str) -> None:
    try:
        clean = require_search_text(text)
    except EgressRefusedError as exc:
        assert len(text.strip()) < 8 or text.strip() not in str(exc)
        return
    assert clean == text.strip() and 0 < len(clean) <= 200 and not re.search(r"[\x00-\x1f\x7f]", clean)
    assert not re.search(r"://", clean) and not re.search(r"[\w.+-]+" + "@" + r"[\w-]+\.[\w-]+", clean) and not looks_like_variant_string(clean)


@PROFILE
@given(text=st.text(max_size=60))
def test_a_gene_symbol_is_accepted_only_if_it_is_a_safe_path_segment(text: str) -> None:
    try:
        symbol = require_gene_symbol(text)
    except EgressRefusedError:
        return
    assert re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,38}@?", symbol) and not set("/?#& ") & set(symbol)


@PROFILE
@given(text=st.text(max_size=40))
def test_the_other_guards_raise_only_their_documented_errors(text: str) -> None:
    for guard in (require_uniprot_accession, require_cursor_mark, vep_region_line):
        try:
            guard(text)
        except (EgressRefusedError, InvalidArgumentError):
            pass


@PROFILE
@given(
    chrom=st.sampled_from([*map(str, range(1, 23)), "X", "Y", "MT"]),
    pos=st.integers(1, 2**31 - 1),
    ref=st.text("ACGT", min_size=1, max_size=5),
    alt=st.text("ACGT", min_size=1, max_size=5),
)
def test_a_valid_variant_key_becomes_one_region_line_with_eight_fields(chrom: str, pos: int, ref: str, alt: str) -> None:
    line = vep_region_line(f"{chrom}-{pos}-{ref}-{alt}")
    assert line.split(" ") == [chrom, str(pos), ".", ref, alt, ".", ".", "."]


# ----- parsers ---------------------------------------------------------------------------------------------------------------------


def _requests():
    return [
        (EuropePmcSearch(), EuropePmcSearch().build_request(query="FBN1")),
        (NcbiESearch(), NcbiESearch().build_request(db="pubmed", term="FBN1")),
        (NcbiESearch(), NcbiESearch().build_request(db="clinvar", term="FBN1[gene]")),
        (NcbiESummary(), NcbiESummary().build_request(db="pubmed", ids=["1"])),
        (NcbiESummary(), NcbiESummary().build_request(db="clinvar", ids=["1"])),
        (EnsemblLookupSymbol(), EnsemblLookupSymbol().build_request(symbol="FBN1")),
        (EnsemblVepRegion(), EnsemblVepRegion().build_request(variant_keys=["1-100001-A-G"], assembly="GRCh38", egress_gate_passed=True)),
        (UniProtEntry(), UniProtEntry().build_request(accession="P35555")),
        (UniProtSearch(), UniProtSearch().build_request(gene_symbol="FBN1")),
        (OpenTargetsAssociations(), OpenTargetsAssociations().build_request(ensembl_gene_id="ENSG00000166147")),
        (ChemblTargetByUniprot(), ChemblTargetByUniprot().build_request(accession="P00533")),
        (ChemblMechanism(), ChemblMechanism().build_request(target_chembl_id="CHEMBL203")),
        (MonarchAssociations(), MonarchAssociations().build_request(subject="MONDO:0007947", category="biolink:Association")),
        (MonarchSemsimCompare(), MonarchSemsimCompare().build_request(subjects=["HP:0001250"], objects=["MONDO:0007947"], egress_gate_passed=True)),
    ]


REQUESTS = _requests()


@PROFILE
@given(body=json_values)
def test_every_json_parser_returns_a_result_or_a_connector_error_for_any_json_body(body: object) -> None:
    raw = json.dumps(body).encode()
    for adapter, request in REQUESTS:
        try:
            adapter.parse_response(request, Response(200, (), raw), retrieved_at=RETRIEVED_AT)
        except ConnectorError:
            pass


@PROFILE
@given(raw=st.binary(max_size=300))
def test_every_json_parser_returns_a_connector_error_for_bytes_that_are_not_json(raw: bytes) -> None:
    for adapter, request in REQUESTS:
        try:
            adapter.parse_response(request, Response(200, (), raw), retrieved_at=RETRIEVED_AT)
        except ConnectorError:
            pass


@PROFILE
@given(
    body=st.one_of(
        st.binary(max_size=200),
        st.text(alphabet="<>/=\"' abcPubmedArticleSetMedlineCitationPMID0123", max_size=200).map(lambda t: t.encode()),
        st.sampled_from([b"<PubmedArticleSet/>", b"<PubmedArticleSet><PubmedArticle/></PubmedArticleSet>", b"<a><b></a>", b"\x00", b""]),
    )
)
def test_the_xml_parser_raises_only_a_parse_error_for_any_bytes(body: bytes) -> None:
    request = NcbiEFetch().build_request(db="pubmed", ids=["1"])
    try:
        NcbiEFetch().parse_response(request, Response(200, (), body), retrieved_at=RETRIEVED_AT)
    except ParseError:
        pass


@PROFILE
@given(value=json_values)
def test_value_helpers_never_raise(value: object) -> None:
    assert as_int(value) is None or isinstance(as_int(value), int)
    assert isinstance(as_str(value), str)


@PROFILE
@given(text=st.text(max_size=30))
def test_as_int_accepts_only_ascii_digit_strings(text: str) -> None:
    result = as_int(text)
    if result is not None:
        assert re.fullmatch(r"\s*-?[0-9]{1,18}\s*", text)


# ----- fixtures, diffs, redaction ----------------------------------------------------------------------------------------------------


@PROFILE
@given(body=json_values, params=pairs)
def test_a_fixture_round_trips_any_json_body_and_keeps_its_request_key(body: object, params: list[tuple[str, str]]) -> None:
    request = make_request("GET", "https://www.ebi.ac.uk/europepmc/webservices/rest/search", params=params)
    raw = compact_json_bytes(body)
    fixture = Fixture(RECORDED, "demo", "europepmc.search", request, Response(200, (), raw), {"recorded_on": "2026-12-23", "note": "n"})
    loaded = fixture_from_dict(json.loads(json.dumps(fixture_to_dict(fixture))))
    assert loaded.response.body == raw and loaded.key == fixture.key


@PROFILE
@given(value=json_values, other=json_values)
def test_a_diff_of_equal_documents_is_empty_and_a_diff_never_raises(value: object, other: object) -> None:
    assert diff_json(value, value) == []
    assert isinstance(diff_json(value, other), list)


@PROFILE
@given(body=json_values)
def test_europe_pmc_redaction_leaves_no_abstract_affiliation_or_author_id_key_anywhere(body: object) -> None:
    wrapped = {"resultList": {"result": [{"abstractText": "x", "authorIdList": 1, "nested": body}]}, "affiliation": "y"}
    text = redact_europepmc_json(json.dumps(wrapped).encode()).decode()
    walked: list[str] = []

    def keys(node: object) -> None:
        if isinstance(node, dict):
            for key, child in node.items():
                walked.append(key)
                keys(child)
        elif isinstance(node, list):
            for child in node:
                keys(child)

    keys(json.loads(text))
    assert not {"abstractText", "authorIdList", "affiliation", "authorAffiliationDetailsList", "authorId", "authorAffiliation"} & set(walked)


# ----- the AlphaFold Server preparer -----------------------------------------------------------------------------------------------------


@PROFILE
@given(sequence=st.text(AMINO_ACIDS, min_size=2, max_size=300), data=st.data())
def test_one_substitution_changes_exactly_one_residue_and_nothing_else(sequence: str, data: st.DataObject) -> None:
    position = data.draw(st.integers(1, len(sequence)))
    alt = data.draw(st.sampled_from([a for a in AMINO_ACIDS if a != sequence[position - 1]]))
    attestation = NonCommercialAttestation("stmt-1", "user-1", RETRIEVED_AT, True, False)
    handoff = AlphaFoldServerPreparer().prepare(
        source=Source("P35555", sequence), attestation=attestation, prepared_at=RETRIEVED_AT, substitution=f"{sequence[position - 1]}{position}{alt}"
    )
    result = handoff.paste_blocks[0][1]
    assert len(result) == len(sequence) == handoff.residue_count
    assert [i for i, (a, b) in enumerate(zip(sequence, result)) if a != b] == [position - 1] and result[position - 1] == alt
    assert handoff.platform_submits is False and handoff.cache_results is False


@PROFILE
@given(sequence=st.text(AMINO_ACIDS, min_size=1, max_size=100))
def test_preparing_is_deterministic_for_equal_inputs(sequence: str) -> None:
    attestation = NonCommercialAttestation("stmt-1", "user-1", RETRIEVED_AT, True, False)
    preparer, source = AlphaFoldServerPreparer(), Source("Q9Y6K9", sequence)
    first = preparer.prepare(source=source, attestation=attestation, prepared_at=RETRIEVED_AT)
    assert first == preparer.prepare(source=source, attestation=attestation, prepared_at=RETRIEVED_AT) and first.residue_count == len(sequence)
