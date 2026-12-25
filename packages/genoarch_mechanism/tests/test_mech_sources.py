"""Source adapters: request validation, response parsing on the SYNTHETIC fixtures, policies, and fixture hygiene."""

from __future__ import annotations

import dataclasses
import json
import re

import pytest
from genoarch_connectors.errors import InvalidArgumentError, ParseError
from genoarch_connectors.fixtures_io import load_directory
from genoarch_connectors.wire import Response
from genoarch_mechanism import sources as S
from mech_helpers import EXAMPLES

FIXTURES = EXAMPLES / "fixtures"
RETRIEVED = "2026-12-25T12:00:00Z"
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def test_every_fixture_is_synthetic_and_named_so():
    files = sorted(FIXTURES.rglob("*.json"))
    assert len(files) >= 20
    for path in files:
        assert path.parent.name == "synthetic" and path.name.startswith("SYNTHETIC_")
        header = json.loads(path.read_text(encoding="utf-8"))
        assert "SYNTHETIC" in json.dumps(header)[:600]
    assert {f.kind for f in load_directory(FIXTURES)} == {"SYNTHETIC"}


def test_no_fixture_or_policy_holds_an_address_or_a_credential():
    for path in FIXTURES.rglob("*.json"):
        text = path.read_text(encoding="utf-8")
        assert not EMAIL.search(text), path.name
        assert "mailto" not in text.lower() and "bearer" not in text.lower(), path.name
    for adapter_class in S.ADAPTER_CLASSES:
        text = repr(dataclasses.asdict(adapter_class.policy))
        assert not EMAIL.search(text) and "mailto" not in text.lower()
        assert adapter_class.policy.egress_level == "E1"
        assert adapter_class.policy.unverified and adapter_class.policy.plan_sections


def test_caller_identity_is_generic():
    assert S.CALLER_IDENTITY == "udp-research"


def test_gtex_request_needs_a_versioned_id():
    adapter = S.GtexMedianExpression()
    request = adapter.build_request(gencode_id="ENSG_SYNTH_A.1")
    assert dict(request.params) == {"gencodeId": "ENSG_SYNTH_A.1", "datasetId": "gtex_v8"}
    for bad in ("ENSG_SYNTH_A", "", "A.B", None):
        with pytest.raises(InvalidArgumentError):
            adapter.build_request(gencode_id=bad)  # type: ignore[arg-type]
    with pytest.raises(InvalidArgumentError):
        adapter.build_request(gencode_id="ENSG_SYNTH_A.1", dataset_id="bad id")


def test_hpa_host_must_be_www_or_a_release_host():
    adapter = S.HpaGene()
    assert adapter.build_request(ensg="ENSG_SYNTH_A").url == "https://www.proteinatlas.org/ENSG_SYNTH_A.json"
    assert adapter.build_request(ensg="ENSG_SYNTH_A", host="v25.proteinatlas.org").url.startswith("https://v25.")
    for host in ("evil.example.org", "v25.proteinatlas.org.evil.org", "proteinatlas.org", "", "v.proteinatlas.org"):
        with pytest.raises(InvalidArgumentError):
            adapter.build_request(ensg="ENSG_SYNTH_A", host=host)
    with pytest.raises(InvalidArgumentError):
        adapter.build_request(ensg="../etc")


def test_string_requests():
    ids = S.StringGetIds()
    assert dict(ids.build_request(identifiers=["GENE_A"]).params)["species"] == "9606"
    with pytest.raises(InvalidArgumentError):
        ids.build_request(identifiers=[])
    net = S.StringNetwork()
    request = net.build_request(identifiers=["A", "B"], required_score=700)
    assert dict(request.params)["required_score"] == "700" and dict(request.params)["caller_identity"] == "udp-research"
    for kwargs in (
        {"identifiers": ["A"]},
        {"identifiers": "AB"},
        {"identifiers": ["A", "B"], "required_score": 1001},
        {"identifiers": ["A", "B"], "required_score": True},
    ):
        with pytest.raises(InvalidArgumentError):
            net.build_request(**kwargs)


def test_ucsc_request_rules():
    adapter = S.UcscTrackData()
    request = adapter.build_request(genome="hg38", track="phyloP100way", chrom="chr5", start=100, end=101)
    assert dict(request.params)["genome"] == "hg38"
    for kwargs in (
        {"genome": "hg19", "track": "t", "chrom": "chr5", "start": 1, "end": 2},
        {"genome": "hg38", "track": "t", "chrom": "chr5", "start": 5, "end": 5},
        {"genome": "hg38", "track": "t", "chrom": "chr5", "start": -1, "end": 5},
        {"genome": "hg38", "track": "t", "chrom": "chr5", "start": 0, "end": 200000},
        {"genome": "hg38", "track": "t t", "chrom": "chr5", "start": 0, "end": 5},
    ):
        with pytest.raises(InvalidArgumentError):
            adapter.build_request(**kwargs)


def test_alliance_request():
    request = S.AlliancePhenotypes().build_request(gene_id="MGI:SYNTH_A1")
    assert request.url.endswith("/gene/MGI:SYNTH_A1/phenotypes")
    with pytest.raises(InvalidArgumentError):
        S.AlliancePhenotypes().build_request(gene_id="a b")


def test_every_fixture_parses_with_its_adapter():
    by_name = {cls.name: cls() for cls in S.ADAPTER_CLASSES}
    assert len(by_name) == len(S.ADAPTER_CLASSES) == 7
    seen = set()
    for fixture in load_directory(FIXTURES):
        adapter = by_name[fixture.adapter]
        result = adapter.parse_response(fixture.request, fixture.replay_response(), retrieved_at=RETRIEVED)
        assert result.origin.startswith("replay:SYNTHETIC")
        assert result.content_hash.startswith("sha256:")
        seen.add(fixture.adapter)
    assert seen == set(by_name)


def test_malformed_bodies_are_parse_errors():
    gtex = S.GtexMedianExpression()
    request = gtex.build_request(gencode_id="ENSG_SYNTH_A.1")
    for body in (b"not json", b'{"data": [{"tissueSiteDetailId": "x", "median": "high"}]}', b'{"data": {}}', b"[]"):
        with pytest.raises(ParseError):
            gtex.parse_response(request, Response(200, (("content-type", "application/json"),), body, "test"), retrieved_at=RETRIEVED)


def test_zero_rows_are_a_result_not_an_error():
    gtex = S.GtexMedianExpression()
    request = gtex.build_request(gencode_id="ENSG_SYNTH_A.1")
    result = gtex.parse_response(request, Response(200, (("content-type", "application/json"),), b'{"data": []}', "test"), retrieved_at=RETRIEVED)
    assert result.records == ()


def test_string_network_ignores_the_text_mining_channel():
    fixture = next(f for f in load_directory(FIXTURES) if f.adapter == "string.network")
    result = S.StringNetwork().parse_response(fixture.request, fixture.replay_response(), retrieved_at=RETRIEVED)
    assert result.edges
    for edge in result.edges:
        assert not hasattr(edge, "tscore")
