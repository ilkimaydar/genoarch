"""Open Targets (GraphQL), ChEMBL (share-alike) and Monarch adapters. Fixtures are SYNTHETIC: these tests check the parser's rules."""

from __future__ import annotations

import json

import pytest
from conn_helpers import FIXTURE_PARAMS, RETRIEVED_AT, fixed_clock, fixture_by_id, replay_all
from genoarch_connectors import (
    ChemblMechanism,
    ChemblTargetByUniprot,
    MonarchAssociations,
    MonarchSemsimCompare,
    OpenTargetsAssociations,
    fetch,
)
from genoarch_connectors.adapters.chembl import CHEMBL_POLICY, TAINT
from genoarch_connectors.adapters.monarch import SEMSIM_POLICY
from genoarch_connectors.adapters.opentargets import DEFAULT_ENDPOINT, OPEN_TARGETS_POLICY, QUERY_TEMPLATE
from genoarch_connectors.errors import EgressRefusedError, InvalidArgumentError, NotFoundError, ParseError, UpstreamError, UpstreamUnavailableError
from genoarch_connectors.fixtures_io import SYNTHETIC
from genoarch_connectors.policy import E1, E3
from genoarch_connectors.wire import Response, request_key

OT, TARGETS, MECHANISMS, ASSOC, SEMSIM = OpenTargetsAssociations(), ChemblTargetByUniprot(), ChemblMechanism(), MonarchAssociations(), MonarchSemsimCompare()
GENE = "ENSG00000999901"


def parse(adapter, request, body: object, status: int = 200):
    raw = body if isinstance(body, bytes) else json.dumps(body).encode()
    return adapter.parse_response(request, Response(status, (), raw), retrieved_at=RETRIEVED_AT)


def ot_body(rows: list, symbol: str = "GENE_A") -> dict:
    return {"data": {"target": {"approvedSymbol": symbol, "associatedDiseases": {"rows": rows}}}}


# ----- Open Targets -------------------------------------------------------------------------------------------------------


def test_the_open_targets_request_is_a_post_with_a_fixed_query_and_the_gene_as_a_variable() -> None:
    request = OT.build_request(ensembl_gene_id=GENE, size=25)
    assert request.method == "POST" and request.url == DEFAULT_ENDPOINT == "https://api.platform.opentargets.org/api/v4/graphql"
    body = json.loads(request.body)
    assert body == {"query": QUERY_TEMPLATE % 25, "variables": {"g": GENE}}
    assert "$g" in body["query"] and GENE not in body["query"]
    assert request.header("content-type") == "application/json" and request.header("accept") == "application/json"


def test_the_endpoint_is_a_constructor_argument_because_the_plan_documents_two_paths() -> None:
    other = OpenTargetsAssociations("https://api.platform.opentargets.org/graphql")
    assert other.build_request(ensembl_gene_id=GENE).url == "https://api.platform.opentargets.org/graphql"
    for bad in ("http://api.platform.opentargets.org/graphql", "https://api.platform.opentargets.org/graphql?x=1", "graphql"):
        with pytest.raises(ValueError):
            OpenTargetsAssociations(bad)


@pytest.mark.parametrize("gene", ["BRCA1", "ENSG123", "ENSG00000999901 OR 1", "ensg00000999901", "", None])
def test_only_an_ensembl_gene_id_can_reach_the_variables(gene: object) -> None:
    with pytest.raises(EgressRefusedError):
        OT.build_request(ensembl_gene_id=gene)  # type: ignore[arg-type]


@pytest.mark.parametrize("size", [0, 101, True, "25", None, 2.5])
def test_the_page_size_is_a_bounded_integer_and_is_the_only_thing_interpolated(size: object) -> None:
    with pytest.raises(InvalidArgumentError):
        OT.build_request(ensembl_gene_id=GENE, size=size)  # type: ignore[arg-type]
    assert json.loads(OT.build_request(ensembl_gene_id=GENE, size=7).body)["query"] == QUERY_TEMPLATE % 7


def test_the_open_targets_fixtures_have_the_requests_keys() -> None:
    for name in ("opentargets_associations_gene_a", "opentargets_target_not_found"):
        assert request_key(OT.build_request(**FIXTURE_PARAMS[name])) == fixture_by_id(name).key


def test_the_synthetic_open_targets_associations_parse() -> None:
    result = fetch(OT, replay_all(), clock=fixed_clock, **FIXTURE_PARAMS["opentargets_associations_gene_a"])
    assert (result.ensembl_gene_id, result.approved_symbol, result.returned_count, result.truncated) == (GENE, "GENE_A", 2, False)
    assert [(a.disease_id, a.disease_name, a.score) for a in result.associations] == [
        ("SYNTH_0000001", "Synthetic disease A", 0.91),
        ("SYNTH_0000002", "Synthetic disease B", 0.42),
    ]
    assert (result.licence_class, result.release, result.origin, result.licence_taint) == ("A", None, "replay:SYNTHETIC", None)


def test_a_full_page_of_associations_is_marked_truncated() -> None:
    rows = [{"score": 0.5, "disease": {"id": f"D{n}", "name": "n"}} for n in range(3)]
    assert parse(OT, OT.build_request(ensembl_gene_id=GENE, size=3), ot_body(rows)).truncated is True
    assert parse(OT, OT.build_request(ensembl_gene_id=GENE, size=4), ot_body(rows)).truncated is False


def test_a_null_target_is_not_found_and_not_an_empty_result() -> None:
    with pytest.raises(NotFoundError, match="target not found"):
        fetch(OT, replay_all(), clock=fixed_clock, **FIXTURE_PARAMS["opentargets_target_not_found"])


def test_graphql_errors_without_data_are_an_upstream_error_and_are_not_echoed() -> None:
    with pytest.raises(UpstreamError) as raised:
        parse(OT, OT.build_request(ensembl_gene_id=GENE), {"errors": [{"message": "secret server detail"}]})
    assert "secret server detail" not in str(raised.value)


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"data": []},
        ot_body("x"),
        {"data": {"target": {"associatedDiseases": {}}}},
        ot_body([{"score": "high", "disease": {"id": "D1"}}]),
        ot_body([{"score": True, "disease": {"id": "D1"}}]),
    ],
    ids=["no-data", "data-list", "rows-string", "no-rows", "string-score", "bool-score"],
)
def test_malformed_open_targets_bodies_are_parse_errors(body: object) -> None:
    with pytest.raises(ParseError):
        parse(OT, OT.build_request(ensembl_gene_id=GENE), body)


def test_an_association_without_a_disease_id_is_a_parse_error() -> None:
    with pytest.raises(ParseError, match="disease id"):
        parse(OT, OT.build_request(ensembl_gene_id=GENE), ot_body([{"score": 0.1, "disease": {"name": "n"}}]))


def test_open_targets_statuses_are_typed() -> None:
    request = OT.build_request(ensembl_gene_id=GENE)
    for status, error in ((429, UpstreamUnavailableError), (502, UpstreamUnavailableError), (400, UpstreamError), (404, NotFoundError)):
        with pytest.raises(error):
            parse(OT, request, b"", status=status)


def test_the_open_targets_policy_is_class_a_with_the_0_5_second_spacing_of_ce_055() -> None:
    assert (OPEN_TARGETS_POLICY.licence_class, OPEN_TARGETS_POLICY.min_interval_s, OPEN_TARGETS_POLICY.egress_level) == ("A", 0.5, E1)
    assert "CE-055" in OPEN_TARGETS_POLICY.rate_limit_note and any("S09" in item for item in OPEN_TARGETS_POLICY.unverified)


# ----- ChEMBL -------------------------------------------------------------------------------------------------------------------


def test_chembl_requests() -> None:
    target = TARGETS.build_request(accession="P00533", limit=20)
    assert target.url == "https://www.ebi.ac.uk/chembl/api/data/target.json" and dict(target.params) == {
        "target_components__accession": "P00533",
        "limit": "20",
    }
    mechanism = MECHANISMS.build_request(target_chembl_id="CHEMBL203")
    assert mechanism.url == "https://www.ebi.ac.uk/chembl/api/data/mechanism.json" and dict(mechanism.params) == {
        "target_chembl_id": "CHEMBL203",
        "limit": "100",
    }


@pytest.mark.parametrize("limit", [0, 101, True, "20", None])
def test_the_chembl_limit_is_bounded(limit: object) -> None:
    with pytest.raises(InvalidArgumentError):
        TARGETS.build_request(accession="P00533", limit=limit)  # type: ignore[arg-type]
    with pytest.raises(InvalidArgumentError):
        MECHANISMS.build_request(target_chembl_id="CHEMBL203", limit=limit)  # type: ignore[arg-type]


def test_chembl_ids_and_accessions_are_checked() -> None:
    for bad in ("chembl203", "CHEMBL", "CHEMBL203;x", ""):
        with pytest.raises(EgressRefusedError):
            MECHANISMS.build_request(target_chembl_id=bad)
    for bad in ("p00533", "P0053", "P00533 OR x"):
        with pytest.raises(EgressRefusedError):
            TARGETS.build_request(accession=bad)


def test_the_chembl_fixtures_have_the_requests_keys() -> None:
    assert request_key(TARGETS.build_request(**FIXTURE_PARAMS["chembl_target_by_uniprot_a0syn1"])) == fixture_by_id("chembl_target_by_uniprot_a0syn1").key
    assert request_key(MECHANISMS.build_request(**FIXTURE_PARAMS["chembl_mechanism_chembl9999901"])) == fixture_by_id("chembl_mechanism_chembl9999901").key


def test_the_synthetic_target_parses_and_carries_the_share_alike_taint() -> None:
    result = fetch(TARGETS, replay_all(), clock=fixed_clock, **FIXTURE_PARAMS["chembl_target_by_uniprot_a0syn1"])
    assert [(t.target_chembl_id, t.pref_name, t.target_type, t.organism) for t in result.targets] == [
        ("CHEMBL9999901", "Synthetic protein A", "SINGLE PROTEIN", "Homo sapiens")
    ]
    assert (result.licence_class, result.licence_taint, result.total_count, result.truncated) == ("C", "CC-BY-SA-3.0", 1, False)


def test_the_synthetic_mechanisms_parse_the_four_fields_the_plan_names() -> None:
    result = fetch(MECHANISMS, replay_all(), clock=fixed_clock, **FIXTURE_PARAMS["chembl_mechanism_chembl9999901"])
    first, second = result.mechanisms
    assert (first.action_type, first.direct_interaction, first.max_phase, first.mechanism_ref_count) == ("INHIBITOR", True, 4.0, 1)
    assert (second.action_type, second.direct_interaction, second.max_phase, second.mechanism_of_action, second.mechanism_ref_count) == (
        "MODULATOR",
        False,
        2.0,
        None,
        0,
    )
    assert result.licence_taint == TAINT == "CC-BY-SA-3.0"


def test_a_partial_chembl_row_leaves_the_missing_fields_none() -> None:
    body = {"mechanisms": [{"max_phase": "4", "direct_interaction": "yes"}], "page_meta": {"total_count": 5}}
    result = parse(MECHANISMS, MECHANISMS.build_request(target_chembl_id="CHEMBL1"), body)
    row = result.mechanisms[0]
    assert (row.max_phase, row.direct_interaction, row.action_type, row.molecule_chembl_id) == (None, None, None, None)
    assert result.truncated is True and result.total_count == 5


def test_a_chembl_target_without_an_id_is_a_parse_error() -> None:
    with pytest.raises(ParseError, match="target_chembl_id"):
        parse(TARGETS, TARGETS.build_request(accession="P00533"), {"targets": [{"pref_name": "x"}]})


@pytest.mark.parametrize("body", [b"nope", {}, {"targets": {}}, {"targets": ["x"]}], ids=["not-json", "no-targets", "targets-object", "target-string"])
def test_malformed_chembl_target_bodies_are_parse_errors(body: object) -> None:
    with pytest.raises(ParseError):
        parse(TARGETS, TARGETS.build_request(accession="P00533"), body)


def test_chembl_statuses_are_typed() -> None:
    request = MECHANISMS.build_request(target_chembl_id="CHEMBL203")
    for status, error in ((404, NotFoundError), (429, UpstreamUnavailableError), (500, UpstreamUnavailableError), (400, UpstreamError)):
        with pytest.raises(error):
            parse(MECHANISMS, request, b"", status=status)


def test_the_chembl_policy_is_share_alike_and_shares_the_europe_pmc_host_gap() -> None:
    assert (CHEMBL_POLICY.licence_class, CHEMBL_POLICY.licence_taint, CHEMBL_POLICY.host, CHEMBL_POLICY.min_interval_s) == (
        "C",
        "CC-BY-SA-3.0",
        "www.ebi.ac.uk",
        1.0,
    )
    assert "CE-067" in CHEMBL_POLICY.licence_note and "D1" in CHEMBL_POLICY.licence_note
    assert ChemblTargetByUniprot.fixture_kind == ChemblMechanism.fixture_kind == SYNTHETIC


# ----- Monarch ------------------------------------------------------------------------------------------------------------------


def test_the_monarch_association_request() -> None:
    request = ASSOC.build_request(subject="MONDO:0007947", category="biolink:DiseaseToPhenotypicFeatureAssociation", limit=100)
    assert request.url == "https://api.monarchinitiative.org/v3/api/association"
    assert dict(request.params) == {"subject": "MONDO:0007947", "category": "biolink:DiseaseToPhenotypicFeatureAssociation", "limit": "100"}


def test_monarch_inputs_are_checked() -> None:
    for kwargs in ({"subject": "MONDO"}, {"subject": "a b:1"}, {"category": "DiseaseToPhenotypicFeatureAssociation"}):
        with pytest.raises(EgressRefusedError):
            ASSOC.build_request(**{"subject": "MONDO:0007947", "category": "biolink:Association", **kwargs})
    for limit in (0, 501, True, "10"):
        with pytest.raises(InvalidArgumentError):
            ASSOC.build_request(subject="MONDO:0007947", category="biolink:Association", limit=limit)  # type: ignore[arg-type]


def test_the_synthetic_monarch_associations_parse() -> None:
    result = fetch(ASSOC, replay_all(), clock=fixed_clock, **FIXTURE_PARAMS["monarch_association_mondo_9999901"])
    assert [(a.subject, a.predicate, a.object, a.object_label) for a in result.associations] == [
        ("MONDO:9999901", "biolink:has_phenotype", "HP:9999901", "Synthetic phenotype A"),
        ("MONDO:9999901", "biolink:has_phenotype", "HP:9999902", "Synthetic phenotype B"),
    ]
    assert (result.total_count, result.truncated, result.licence_class) == (2, False, "B")
    assert "L02A-09" in result.licence_note


def test_an_association_without_a_subject_or_object_is_a_parse_error() -> None:
    request = ASSOC.build_request(subject="MONDO:0007947", category="biolink:Association")
    for item in ({"object": "HP:1"}, {"subject": "MONDO:1"}):
        with pytest.raises(ParseError):
            parse(ASSOC, request, {"items": [item], "total": 1})
    with pytest.raises(ParseError):
        parse(ASSOC, request, {"total": 1})


def test_a_monarch_page_shorter_than_its_total_is_truncated() -> None:
    request = ASSOC.build_request(subject="MONDO:0007947", category="biolink:Association")
    result = parse(ASSOC, request, {"items": [{"subject": "MONDO:1", "object": "HP:1"}], "total": 9})
    assert (result.returned_count, result.total_count, result.truncated) == (1, 9, True)


def test_semsim_is_an_e3_egress_and_refuses_without_the_gate_flag() -> None:
    for flag in (False, "yes", 1, None):
        with pytest.raises(EgressRefusedError, match="E3"):
            SEMSIM.build_request(subjects=["HP:0001250"], objects=["MONDO:0007947"], egress_gate_passed=flag)  # type: ignore[arg-type]
    request = SEMSIM.build_request(subjects=["HP:0001250", "HP:0001263"], objects=["MONDO:0007947"], egress_gate_passed=True)
    assert request.url == "https://api.monarchinitiative.org/v3/api/semsim/compare"
    assert dict(request.params) == {"subjects": "HP:0001250,HP:0001263", "objects": "MONDO:0007947"}


@pytest.mark.parametrize(
    ("subjects", "objects"),
    [
        ([], ["MONDO:1"]),
        (["HP:123"], ["MONDO:1"]),
        (["HP:0001250", "HP:0001250"], ["MONDO:1"]),
        (["HP:0001250"], []),
        (["HP:0001250"], "MONDO:1"),
        (["HP:0001250"], ["MONDO:1"] * 21),
        (["HP:0001250"], ["x"]),
    ],
    ids=["no-terms", "short-id", "duplicate", "no-objects", "objects-string", "21-objects", "bad-curie"],
)
def test_semsim_inputs_are_checked(subjects: object, objects: object) -> None:
    with pytest.raises(EgressRefusedError):
        SEMSIM.build_request(subjects=subjects, objects=objects, egress_gate_passed=True)  # type: ignore[arg-type]


def test_the_synthetic_semsim_body_passes_through_with_sorted_keys() -> None:
    result = fetch(SEMSIM, replay_all(), clock=fixed_clock, **FIXTURE_PARAMS["monarch_semsim_compare_two_terms"])
    assert json.loads(result.payload_json) == {"placeholder": "response shape not documented in A4; this body carries no modelled field"}
    assert result.returned_count == 1 and result.query == "objects=MONDO%3A9999901&subjects=HP%3A9999901%2CHP%3A9999902"
    assert request_key(SEMSIM.build_request(**FIXTURE_PARAMS["monarch_semsim_compare_two_terms"])) == fixture_by_id("monarch_semsim_compare_two_terms").key


def test_semsim_payload_keys_are_sorted_whatever_order_the_service_used() -> None:
    request = SEMSIM.build_request(subjects=["HP:0001250"], objects=["MONDO:1"], egress_gate_passed=True)
    result = parse(SEMSIM, request, b'{"b": 1, "a": {"d": 1, "c": 2}}')
    assert result.payload_json == '{"a":{"c":2,"d":1},"b":1}' and result.returned_count == 2


def test_semsim_failed_statuses_are_typed_and_the_policy_is_e3() -> None:
    request = SEMSIM.build_request(subjects=["HP:0001250"], objects=["MONDO:1"], egress_gate_passed=True)
    with pytest.raises(UpstreamUnavailableError):
        parse(SEMSIM, request, b"", status=503)
    assert SEMSIM_POLICY.egress_level == E3 and "not consent" in SEMSIM_POLICY.egress_note
    assert any("path form" in item for item in SEMSIM_POLICY.unverified)
