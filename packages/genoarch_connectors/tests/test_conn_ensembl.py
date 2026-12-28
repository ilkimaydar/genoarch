"""Ensembl REST adapters (gene lookup, VEP region). Fixtures are SYNTHETIC: the tests check the parser's rules, not the service."""

from __future__ import annotations

import json

import pytest
from conn_helpers import FIXTURE_PARAMS, RETRIEVED_AT, fixed_clock, fixture_by_id, replay_all
from genoarch_connectors import EnsemblLookupSymbol, EnsemblVepRegion, fetch
from genoarch_connectors.adapters.ensembl import LOOKUP_POLICY, VEP_POLICY
from genoarch_connectors.errors import EgressRefusedError, InvalidArgumentError, NotFoundError, ParseError, UpstreamError, UpstreamUnavailableError
from genoarch_connectors.fixtures_io import SYNTHETIC
from genoarch_connectors.policy import E1, E2
from genoarch_connectors.wire import Response, request_key

LOOKUP, VEP = EnsemblLookupSymbol(), EnsemblVepRegion()
VEP_PARAMS = FIXTURE_PARAMS["ensembl_vep_region_two_variants"]


def vep_response(items: list, variants: tuple[str, ...] = ("1-100001-A-G", "2-200002-C-T")):
    request = VEP.build_request(variant_keys=list(variants), assembly="GRCh38", egress_gate_passed=True)
    return request, VEP.parse_response(request, Response(200, (), json.dumps(items).encode()), retrieved_at=RETRIEVED_AT)


# ----- lookup -----------------------------------------------------------------------------------------------------------


def test_lookup_puts_the_symbol_in_the_path_and_expands_by_default() -> None:
    request = LOOKUP.build_request(symbol="FBN1")
    assert request.method == "GET" and request.url == "https://rest.ensembl.org/lookup/symbol/homo_sapiens/FBN1"
    assert dict(request.params) == {"expand": "1"} and request.header("accept") == "application/json"
    assert LOOKUP.build_request(symbol="FBN1", expand=False).params == ()


@pytest.mark.parametrize("symbol", ["../etc/passwd", "a/b", "FBN1?x=1", "FBN1#frag", "", "FB N1", "x" * 41])
def test_a_symbol_that_could_change_the_path_is_refused(symbol: str) -> None:
    with pytest.raises(EgressRefusedError):
        LOOKUP.build_request(symbol=symbol)


def test_the_synthetic_lookup_fixture_parses_into_a_gene_with_transcripts() -> None:
    result = fetch(LOOKUP, replay_all(), clock=fixed_clock, **FIXTURE_PARAMS["ensembl_lookup_symbol_gene_a"])
    assert (result.gene_id, result.symbol, result.species, result.assembly_name, result.biotype) == (
        "ENSG00000999901",
        "GENE_A",
        "homo_sapiens",
        "GRCh38",
        "protein_coding",
    )
    assert (result.chromosome, result.start, result.end, result.strand) == ("1", 100000, 120000, 1)
    assert [(t.id, t.is_canonical) for t in result.transcripts] == [("ENST00000999901", True), ("ENST00000999902", False)]
    assert result.origin == "replay:SYNTHETIC" and result.source == "Ensembl REST: lookup" and result.licence_class == "B"


def test_a_gene_object_needs_only_an_id_and_everything_else_may_be_missing() -> None:
    request = LOOKUP.build_request(symbol="X1")
    result = LOOKUP.parse_response(request, Response(200, (), b'{"id": "ENSG00000999903"}'), retrieved_at=RETRIEVED_AT)
    assert (result.gene_id, result.symbol, result.start, result.strand, result.transcripts) == ("ENSG00000999903", "", None, None, ())


@pytest.mark.parametrize("body", [b"{}", b'{"id": ""}', b"[]", b"nope"], ids=["no-id", "empty-id", "array", "not-json"])
def test_a_gene_object_without_an_id_or_json_is_a_parse_error(body: bytes) -> None:
    with pytest.raises(ParseError):
        LOOKUP.parse_response(LOOKUP.build_request(symbol="X1"), Response(200, (), body), retrieved_at=RETRIEVED_AT)


@pytest.mark.parametrize(("status", "error"), [(404, NotFoundError), (429, UpstreamUnavailableError), (503, UpstreamUnavailableError), (400, UpstreamError)])
def test_lookup_failed_statuses_are_typed(status: int, error: type) -> None:
    with pytest.raises(error):
        LOOKUP.parse_response(LOOKUP.build_request(symbol="X1"), Response(status, (), b"{}"), retrieved_at=RETRIEVED_AT)


# ----- VEP: building ---------------------------------------------------------------------------------------------------------


def test_vep_builds_a_post_with_region_lines_in_canonical_json() -> None:
    request = VEP.build_request(**VEP_PARAMS)
    assert request.method == "POST" and request.url == "https://rest.ensembl.org/vep/human/region"
    assert json.loads(request.body) == {"variants": ["1 100001 . A G . . .", "2 200002 . C T . . ."]}
    assert request.body == b'{"variants":["1 100001 . A G . . .","2 200002 . C T . . ."]}'
    assert request.header("content-type") == "application/json" and request.params == ()


def test_vep_refuses_to_build_without_the_gate_flag_being_exactly_true() -> None:
    for flag in (False, "yes", 1, None):
        with pytest.raises(EgressRefusedError, match="E2"):
            VEP.build_request(variant_keys=["1-100001-A-G"], assembly="GRCh38", egress_gate_passed=flag)  # type: ignore[arg-type]
    with pytest.raises(EgressRefusedError):
        VEP.build_request(variant_keys=["1-100001-A-G"], assembly="GRCh38")


@pytest.mark.parametrize("assembly", ["GRCh37", "hg38", "", None])
def test_only_grch38_is_built(assembly: object) -> None:
    with pytest.raises(InvalidArgumentError, match="GRCh38"):
        VEP.build_request(variant_keys=["1-100001-A-G"], assembly=assembly, egress_gate_passed=True)  # type: ignore[arg-type]


@pytest.mark.parametrize("keys", [[], "1-100001-A-G", ["1-100001-A-G"] * 201, None], ids=["empty", "string", "201-variants", "none"])
def test_vep_takes_one_to_200_variants(keys: object) -> None:
    with pytest.raises(InvalidArgumentError, match="between 1 and 200"):
        VEP.build_request(variant_keys=keys, assembly="GRCh38", egress_gate_passed=True)  # type: ignore[arg-type]


def test_vep_accepts_200_variants() -> None:
    request = VEP.build_request(variant_keys=[f"1-{n}-A-G" for n in range(1, 201)], assembly="GRCh38", egress_gate_passed=True)
    assert len(json.loads(request.body)["variants"]) == 200


def test_a_malformed_variant_key_is_refused_and_not_echoed() -> None:
    with pytest.raises(EgressRefusedError) as raised:
        VEP.build_request(variant_keys=["1-100001-A-G", "chr1-badkey-1-N"], assembly="GRCh38", egress_gate_passed=True)
    assert "badkey" not in str(raised.value)


def test_the_request_key_of_the_vep_fixture_matches() -> None:
    assert request_key(VEP.build_request(**VEP_PARAMS)) == fixture_by_id("ensembl_vep_region_two_variants").key
    assert request_key(LOOKUP.build_request(**FIXTURE_PARAMS["ensembl_lookup_symbol_gene_a"])) == fixture_by_id("ensembl_lookup_symbol_gene_a").key


# ----- VEP: parsing ----------------------------------------------------------------------------------------------------------


def test_the_synthetic_vep_fixture_parses_aligned_to_the_variants_sent() -> None:
    result = fetch(VEP, replay_all(), clock=fixed_clock, **VEP_PARAMS)
    first, second = result.annotations
    assert (first.input_line, first.variant_index, first.most_severe_consequence) == ("1 100001 . A G . . .", 0, "missense_variant")
    assert (second.input_line, second.variant_index, second.most_severe_consequence) == ("2 200002 . C T . . .", 1, "intron_variant")
    assert first.mane_select_consequence is not None and first.mane_select_consequence.hgvsp == "ENSP00000999901.1:p.Thr34Ala"
    assert first.mane_select_consequence.impact == "MODERATE" and first.colocated_clin_sig == ("uncertain_significance",)
    assert second.mane_select_consequence is None and second.colocated_clin_sig == () and not first.failed
    assert (result.assembly, result.returned_count, result.total_count) == ("GRCh38", 2, 2)


def test_the_result_query_holds_a_body_hash_and_no_variant_text() -> None:
    result = fetch(VEP, replay_all(), clock=fixed_clock, **VEP_PARAMS)
    assert result.query.startswith("body_sha256=") and "100001" not in result.query and "200002" not in result.query
    assert "100001" not in repr(result.query)


def test_a_result_count_that_differs_from_the_variants_sent_is_a_parse_error() -> None:
    with pytest.raises(ParseError, match="different number"):
        vep_response([{"most_severe_consequence": "intron_variant"}])


def test_an_echoed_input_that_disagrees_with_the_variant_at_that_position_is_a_parse_error() -> None:
    with pytest.raises(ParseError, match="does not match"):
        vep_response([{"input": "1 100001 . A G . . ."}, {"input": "9 999 . A G . . ."}])


def test_an_echoed_input_with_different_spacing_still_matches() -> None:
    _, result = vep_response([{"input": "1  100001  .  A  G  .  .  ."}, {"most_severe_consequence": "intron_variant"}])
    assert [a.variant_index for a in result.annotations] == [0, 1]


def test_a_per_variant_error_entry_marks_that_annotation_as_failed() -> None:
    _, result = vep_response([{"error": "could not annotate"}, {"most_severe_consequence": "intron_variant"}])
    assert [a.failed for a in result.annotations] == [True, False]
    assert "could not annotate" not in repr(result)


def test_missing_vep_fields_become_empty_values() -> None:
    _, result = vep_response([{}, {"transcript_consequences": [{"gene_symbol": "G"}]}])
    assert result.annotations[0].transcript_consequences == () and result.annotations[0].most_severe_consequence == ""
    consequence = result.annotations[1].transcript_consequences[0]
    assert (consequence.gene_symbol, consequence.consequence_terms, consequence.mane_select, consequence.hgvsc) == ("G", (), None, None)


def test_a_vep_body_that_is_not_a_list_is_a_parse_error() -> None:
    request = VEP.build_request(**VEP_PARAMS)
    for body in (b'{"error": "x"}', b"nope"):
        with pytest.raises(ParseError):
            VEP.parse_response(request, Response(200, (), body), retrieved_at=RETRIEVED_AT)


@pytest.mark.parametrize(("status", "error"), [(400, UpstreamError), (429, UpstreamUnavailableError), (500, UpstreamUnavailableError), (404, NotFoundError)])
def test_vep_failed_statuses_are_typed(status: int, error: type) -> None:
    request = VEP.build_request(**VEP_PARAMS)
    with pytest.raises(error) as raised:
        VEP.parse_response(request, Response(status, (), b'{"error":"1 100001 . A G"}'), retrieved_at=RETRIEVED_AT)
    assert "100001" not in str(raised.value)


# ----- policy ------------------------------------------------------------------------------------------------------------------


def test_lookup_is_e1_and_vep_is_e2_and_both_are_synthetic_with_unverified_items() -> None:
    assert (LOOKUP_POLICY.egress_level, VEP_POLICY.egress_level) == (E1, E2)
    assert EnsemblLookupSymbol.fixture_kind == EnsemblVepRegion.fixture_kind == SYNTHETIC
    assert LOOKUP_POLICY.unverified and VEP_POLICY.unverified
    assert "consent" in VEP_POLICY.egress_note and "not consent" in VEP_POLICY.egress_note


def test_the_policy_for_each_request_follows_its_endpoint() -> None:
    assert LOOKUP.policy_for(LOOKUP.build_request(symbol="X1")).source == "Ensembl REST: lookup"
    assert VEP.policy.source == "Ensembl REST: VEP region"
