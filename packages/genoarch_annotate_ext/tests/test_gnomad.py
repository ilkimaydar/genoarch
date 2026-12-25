"""S3-04: the gnomAD GraphQL client, on SYNTHETIC replay fixtures only. No live call is made (LICENCE flag, OD-018)."""

import json

import genoarch_annotate_ext.gnomad as gn
import pytest
from genoarch_annotate import S03Input, Sources, load_fixture, run_s03
from genoarch_annotate.sources import SourceBuildMismatch, SourceRateLimited, SourceUnavailable
from genoarch_annotate_ext.decisions import GnomadTermsPolicy
from genoarch_annotate_ext.replay import GraphqlReplayTransport
from genoarch_connectors.errors import EgressRefusedError, NetworkDisabledError, UpstreamUnavailableError

from ._helpers import NOW, FakeTime, fixture

REPLAY = fixture("gnomad_graphql.synthetic.json")
KEYS = ["7-100000100-C-T", "2-200000200-G-A", "3-300000300-T-C", "3-300000900-G-A"]


def make(failures=(), schema=None, terms=None, gate=True, verify=True):
    transport = GraphqlReplayTransport(schema or REPLAY["schema"], REPLAY["variants"], failures)
    time = FakeTime()
    client = gn.GnomadClient(
        transport, clock=lambda: NOW, monotonic=time.monotonic, sleeper=time.sleep, egress_gate_passed=gate, terms=terms, verify_schema=verify
    )
    return client, transport, time


def test_the_query_holds_the_selection_of_s03_section_3_and_the_variant_id():
    text = gn.build_query("7-100000100-C-T")
    assert 'variantId: "7-100000100-C-T"' in text and "dataset: gnomad_r4" in text
    assert "populations { id ac an ac_hom }" in text and "faf95 { popmax popmax_population }" in text
    assert text.count("joint") == 1 and text.count("exome") == 1 and text.count("genome") == 1


def test_the_records_equal_what_the_r12_replay_source_gives_for_the_same_variants():
    client, _, _ = make()
    mine = client.lookup(KEYS, "GRCh38", "2026-12-23")
    fixture_text = json.dumps(_r12_fixture())
    theirs = load_fixture(fixture_text)["gnomad"].lookup(KEYS, "GRCh38", "2026-12-23")
    assert mine.records == theirs.records
    assert mine.stamp.version == theirs.stamp.version == "v4.1" and mine.stamp.released == "2024-04-19"
    assert mine.stamp.origin == "replay:SYNTHETIC"


def _r12_fixture():
    from pathlib import Path

    import genoarch_annotate

    path = Path(genoarch_annotate.__file__).resolve().parent.parent / "examples" / "s03_annotation_fixture.synthetic.json"
    return json.loads(path.read_text(encoding="utf-8"))


def test_the_s03_pipeline_gives_the_same_variants_with_this_client_in_place_of_the_replay_source():
    base = _r12_fixture()
    inp_path = (
        __import__("pathlib").Path(__import__("genoarch_annotate").__file__).resolve().parent.parent / "examples" / "s03_trio_input.synthetic.json"
    )
    inp = S03Input.from_dict(json.loads(inp_path.read_text(encoding="utf-8")))
    replay = load_fixture(json.dumps(base), inp.build)
    expected = run_s03(inp, Sources(**replay))
    client, _, _ = make()
    swapped = run_s03(inp, Sources(**dict(replay, gnomad=client)))
    assert swapped["variants"] == expected["variants"]
    assert swapped["excluded"] == expected["excluded"]


def test_a_block_is_chosen_joint_first_then_the_single_block_and_never_two_blocks():
    client, _, _ = make()
    only_exome = client.fetch_variant("3-300000900-G-A")
    assert only_exome.block == "exome" and only_exome.ac == 0
    both = client.fetch_variant("6-600000600-A-G")
    assert both.block is None and both.populations == ()  # exome and genome together: no pick (UNVERIFIED rule)
    joint = client.fetch_variant("7-100000100-C-T")
    assert joint.block == "joint"


def test_a_variant_that_gnomad_does_not_hold_has_no_record_and_no_allele_numbers():
    client, _, _ = make()
    result = client.fetch_variant("5-500000500-A-G")
    assert result.found is False and result.an is None and result.populations == ()
    assert "5-500000500-A-G" not in client.lookup(["5-500000500-A-G"], "GRCh38", "2026-12-23").records


def test_groups_outside_the_known_six_are_not_kept_by_default():
    client, _, _ = make()
    assert set(client.lookup(["8-800000800-C-A"], "GRCh38", None).records["8-800000800-C-A"]) == {"mid"}  # "zzz" is not in KNOWN_GROUPS


def test_the_rate_queue_spaces_requests_six_seconds_apart_for_ten_a_minute():
    time = FakeTime()
    queue = gn.RateQueue(10, clock=time.monotonic, sleeper=time.sleep)
    assert queue.interval == 6.0 and gn.QUERIES_PER_MINUTE == 10
    assert queue.wait() == 0.0  # the first request goes at once
    assert queue.wait() == 6.0 and queue.wait() == 6.0
    assert time.slept == [6.0, 6.0] and queue.waited == 12.0 and queue.sent == 3
    time.advance(60)
    assert queue.wait() == 0.0  # a long pause: no wait


def test_the_rate_queue_refuses_a_bad_rate():
    for bad in (0, -1, True, 2.5):
        with pytest.raises(ValueError):
            gn.RateQueue(bad, clock=lambda: 0.0, sleeper=lambda s: None)


def test_a_run_of_variants_is_queued_not_bursted_and_the_cache_answers_a_second_run():
    client, transport, time = make()
    client.lookup(KEYS, "GRCh38", "2026-12-23")
    assert transport.requests == ["introspection"] + KEYS
    assert time.slept == [6.0] * 4  # five requests, four waits
    client.lookup(KEYS, "GRCh38", "2026-12-23")
    assert transport.requests == ["introspection"] + KEYS  # nothing new was sent
    assert client.cache.hits == 4 and len(client.cache) == 4


def test_a_schema_without_the_fields_the_query_needs_stops_before_any_variant_is_sent():
    client, transport, _ = make(schema=REPLAY["schema_incomplete"])
    with pytest.raises(gn.SchemaMismatch) as caught:
        client.lookup(KEYS, "GRCh38", None)
    assert transport.requests == ["introspection"]
    assert "variant.joint.populations.ac" in caught.value.missing and "variant(dataset:)" in caught.value.missing
    assert gn.schema_missing(REPLAY["schema"]) == []


def test_schema_check_can_be_switched_off_only_by_the_caller():
    client, transport, _ = make(schema=REPLAY["schema_incomplete"], verify=False)
    client.lookup(["7-100000100-C-T"], "GRCh38", None)
    assert transport.requests == ["7-100000100-C-T"]


def test_a_variant_string_leaves_only_after_the_egress_gate_passed():
    client, transport, _ = make(gate=False, verify=False)
    with pytest.raises(EgressRefusedError):
        client.lookup(KEYS, "GRCh38", None)
    assert transport.requests == []


@pytest.mark.parametrize("bad", ["chr7-100-C-T", "7-100-C", "91-34-C-T", "7-100-C-T; drop", "", "7-100-C-T\n"])
def test_a_string_that_is_not_a_canonical_variant_key_is_refused_before_a_request_is_built(bad):
    with pytest.raises(EgressRefusedError):
        gn.GnomadVariantAdapter().build_request(variant_id=bad, egress_gate_passed=True)


def test_a_release_after_the_as_of_date_is_not_used():
    client, transport, _ = make()
    assert client.lookup(KEYS, "GRCh38", "2024-04-18") is None
    assert transport.requests == []
    assert client.lookup(KEYS[:1], "GRCh38", "2024-04-19") is not None


def test_a_build_other_than_grch38_is_refused():
    client, _, _ = make()
    with pytest.raises(SourceBuildMismatch) as caught:
        client.lookup(KEYS, "GRCh37", None)
    with pytest.raises(SourceBuildMismatch) as typed:
        client.lookup(KEYS, "take 5 mg daily", None)
    assert "take 5 mg" not in str(typed.value) and "GRCh38" in str(caught.value)  # the build text that was typed is not echoed (VER11-010)


def test_http_429_becomes_the_r12_rate_limited_error_with_its_wait():
    client, _, _ = make(failures=[(429, 7)], verify=False)
    with pytest.raises(SourceRateLimited) as caught:
        client.lookup(KEYS[:1], "GRCh38", None)
    assert caught.value.retry_after == 7


def test_another_upstream_failure_becomes_source_unavailable_without_its_detail():
    client, _, _ = make(failures=[(503, None)], verify=False)
    with pytest.raises(SourceUnavailable):
        client.lookup(KEYS[:1], "GRCh38", None)


def test_the_default_transport_refuses_so_no_live_access_exists():
    client = gn.GnomadClient(None, clock=lambda: NOW, monotonic=lambda: 0.0, sleeper=lambda s: None, egress_gate_passed=True, verify_schema=False)
    with pytest.raises(NetworkDisabledError):
        client.lookup(KEYS[:1], "GRCh38", None)


def test_the_cache_export_is_refused_under_the_default_and_allowed_when_the_owner_value_differs():
    refused, _, _ = make()
    refused.lookup(KEYS[:1], "GRCh38", None)
    with pytest.raises(gn.DerivedTableRefused):
        refused.cache.export()
    allowed, _, _ = make(terms=GnomadTermsPolicy(persist_derived=True))
    allowed.lookup(KEYS[:1], "GRCh38", None)
    rows = allowed.cache.export()
    assert rows and rows[0]["variant_id"] == KEYS[0]
    assert allowed.terms.stamp()["label"] == "OWNER_VALUE_NOT_THE_DEFAULT" and refused.terms.stamp()["label"] == "DEFAULT_ASSUMED"


def test_the_adapter_policy_says_class_c_e2_and_lists_what_is_unverified():
    assert gn.POLICY.licence_class == "C" and gn.POLICY.egress_level == "E2"
    assert any("outer query wrapper" in item for item in gn.POLICY.unverified)
    assert gn.INTROSPECTION_POLICY.egress_level == "E0"


def test_an_error_from_the_upstream_keeps_the_status_for_the_retry_policy():
    err = UpstreamUnavailableError("gnomad", 429, 3)
    assert err.status == 429 and err.retry_after_s == 3


def test_provenance_events_hold_digests_and_counts_never_a_variant_string():
    from genoarch_annotate_ext.events import Emitter

    events = []

    def sink(kind, **fields):
        events.append((kind, fields))

    transport = GraphqlReplayTransport(REPLAY["schema"], REPLAY["variants"])
    time = FakeTime()
    client = gn.GnomadClient(
        transport,
        clock=lambda: NOW,
        monotonic=time.monotonic,
        sleeper=time.sleep,
        egress_gate_passed=True,
        emitter=Emitter(sink, lambda: "2026-12-25T00:00:00Z", "run-1", "annotate_ext_gnomad"),
    )
    client.lookup(KEYS[:2], "GRCh38", None)
    client.lookup(KEYS[:2], "GRCh38", None)
    kinds = [kind for kind, _ in events]
    assert kinds.count("resource_called") == 3 and kinds.count("cache_hit") == 2  # the introspection and two variants, then two cache hits
    text = json.dumps(events, sort_keys=True)
    assert "request_digest" in text and "request_key" not in text and not any(key in text for key in KEYS)
