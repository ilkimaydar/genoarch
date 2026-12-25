"""The gnomAD-SV replay client with its frequency states (S20-10) and the licence and route gate (S20-14)."""

from datetime import datetime, timezone

import pytest
from genoarch_connectors import ReplayTransport
from genoarch_connectors.errors import EgressRefusedError, InvalidArgumentError, ParseError
from genoarch_connectors.wire import Response, canonical_json_bytes
from genoarch_svcnv import Event
from genoarch_svcnv_ext import (
    DEFAULT_SETTINGS,
    GnomadSvRegion,
    LicenceDenied,
    annotsv_e3_plan,
    prefetch_frequencies,
    replay_fixture,
    require_licence,
    scan_object,
    tool_route,
)
from genoarch_svcnv_ext.licence import ROUTES, TOOLS, all_denial_messages


def clock():
    return datetime(2026, 12, 25, tzinfo=timezone.utc)


def event(chrom="3", start=1000000, end=1180000, svtype="DEL"):
    return Event(f"sv-{chrom}-{start}-{end}-{svtype}", chrom, start, end, svtype, (0, 0), (0, 0), (), (), False, None, "unknown")


def body(*records):
    return {"data": {"region": {"structural_variants": [dict(zip(("chrom", "pos", "end", "type", "af"), r)) for r in records]}}}


def transport(*pairs):
    adapter = GnomadSvRegion()
    return ReplayTransport([replay_fixture(adapter, b, chrom=c, start=s, end=e, fixture_id=f"fx{i}") for i, (c, s, e, b) in enumerate(pairs)])


def test_request_carries_the_region_and_nothing_else():
    request = GnomadSvRegion().build_request(chrom="chr3", start=10, end=20, egress_gate_passed=True)
    text = request.body.decode("utf-8")
    assert request.method == "POST" and '"chrom":"3"' in text and '"start":10' in text and '"stop":20' in text
    assert "case" not in text and "phenotype" not in text


@pytest.mark.parametrize(
    "kwargs,error",
    [
        ({"case_id": "c1"}, EgressRefusedError),
        ({"egress_gate_passed": False}, EgressRefusedError),
        ({"chrom": "chr99"}, InvalidArgumentError),
        ({"start": 30}, InvalidArgumentError),
        ({"start": True}, InvalidArgumentError),
        ({"dataset": "gnomad_r2"}, InvalidArgumentError),
    ],
)
def test_bad_requests_are_refused_before_any_transport(kwargs, error):
    args = {"chrom": "3", "start": 10, "end": 20, "egress_gate_passed": True, **kwargs}
    with pytest.raises(error):
        GnomadSvRegion().build_request(**args)


def test_parse_drops_bad_entries_and_counts_them():
    from genoarch_connectors import fetch

    fixture = replay_fixture(
        GnomadSvRegion(),
        body(("3", 5, 9, "del", 0.1), ("3", 9, 5, "DEL", 0.1), ("3", 1, 2, "DEL", 1.5), ("zz", 1, 2, "DEL", 0.1)),
        chrom="3",
        start=1,
        end=100,
        fixture_id="f",
    )
    result = fetch(GnomadSvRegion(), ReplayTransport([fixture]), clock=clock, chrom="3", start=1, end=100, dataset="gnomad_sv_r4", egress_gate_passed=True)
    assert [(r.start, r.end, r.svtype) for r in result.records] == [(5, 9, "DEL")] and result.dropped == 3
    adapter = GnomadSvRegion()
    error_response = Response(200, (("content-type", "application/json"),), canonical_json_bytes({"errors": [{"message": "x"}]}), "replay:SYNTHETIC")
    with pytest.raises(ParseError):
        adapter.parse_response(fixture.request, error_response, retrieved_at="2026-12-25T00:00:00Z")
    empty = Response(200, (("content-type", "application/json"),), canonical_json_bytes({"data": {"region": {}}}), "replay:SYNTHETIC")
    with pytest.raises(ParseError):
        adapter.parse_response(fixture.request, empty, retrieved_at="2026-12-25T00:00:00Z")


def test_prefetch_gives_each_event_a_state_and_never_calls_absence_rare():
    e1, e2, e3 = event(), event("5", 2000000, 2090000), event("9", 300000, 420000)
    t = transport(
        ("3", 1000000, 1180000, body(("3", 1000000, 1180000, "DEL", 0.0002))),
        ("5", 2000000, 2090000, body()),
    )
    out = prefetch_frequencies([e1, e2, e3], t, clock=clock, egress_gate_passed=True)
    assert out.states[e1.id]["state"] == "RARE_OBSERVED" and out.states[e2.id]["state"] == "ABSENT_NOT_CERTIFIED"
    assert out.states[e3.id] == {"dataset": "gnomad_sv_r4", "state": "NOT_QUERIED", "matches": None, "reason": "source_unavailable"}
    assert out.queried == 2 and out.persist is False and out.default_assumed[0]["decision"] == "O3" and len(out.request_keys) == 2


def test_common_record_and_the_budget():
    e1, e2 = event(), event("5", 2000000, 2090000)
    t = transport(("3", 1000000, 1180000, body(("3", 1000000, 1180000, "DEL", 0.05))))
    out = prefetch_frequencies([e1, e2], t, clock=clock, egress_gate_passed=True, budget=1)
    assert out.states[e1.id]["state"] == "COMMON" and out.states[e2.id]["reason"] == "budget_exceeded" and out.not_queried == {e2.id: "budget_exceeded"}


def test_o3_other_value_changes_persist_and_the_label():
    t = transport(("3", 1000000, 1180000, body()))
    other = DEFAULT_SETTINGS.with_value("O3", "thinned_track")
    out = prefetch_frequencies([event()], t, clock=clock, egress_gate_passed=True, settings=other)
    assert out.persist is True and out.default_assumed[0]["label"] == "NON_DEFAULT_ASSUMED"
    view = out.to_dict()
    assert view["queried"] == 1 and "records" not in view and scan_object(view) == []


def test_prefetch_refuses_without_the_gate_flag_and_for_a_closed_resource():
    t = transport(("3", 1000000, 1180000, body()))
    with pytest.raises(EgressRefusedError):
        prefetch_frequencies([event()], t, clock=clock, egress_gate_passed=False)
    with pytest.raises(LicenceDenied):
        prefetch_frequencies([event()], t, clock=clock, egress_gate_passed=True, resource_id="gnomad_sv")
    assert t.served == []  # nothing was sent


def test_a_recorded_decision_opens_a_resource_only_when_it_is_the_one_its_row_names():
    for label in ("refused", "D-S20-5", "yes"):
        with pytest.raises(LicenceDenied):
            require_licence("gnomad_sv", {"gnomad_sv": label})
    require_licence("gnomad_sv", {"gnomad_sv": "D-S20-1"})  # reads a decision, never makes one
    require_licence("synthetic_anything")


def test_default_routes_import_only_and_never_execute():
    for tool in TOOLS.values():
        for route in tool.always:
            verdict = tool_route(tool.tool_id, route)
            assert verdict.allowed and verdict.executes is False
    for tool_id, route in (
        ("annotsv", "worker_e3"),
        ("svanna", "worker"),
        ("expansionhunter", "worker"),
        ("decipher", "worker"),
        ("annotsv", "browser"),
        ("trgt", "import_output"),
    ):
        verdict = tool_route(tool_id, route)
        assert not verdict.allowed and verdict.abstention["code"] == "LICENCE_DENIED" and verdict.executes is False


def test_a_worker_route_needs_the_other_value_the_recorded_decision_and_for_e3_a_consent_reference():
    other = DEFAULT_SETTINGS.with_value("D-S20-2", "worker_e3")
    assert not tool_route("annotsv", "worker_e3", settings=other).allowed
    assert not tool_route("annotsv", "worker_e3", settings=other, decisions={"annotsv": "D-S20-2"}).allowed  # no consent reference
    assert not tool_route("annotsv", "worker_e3", settings=DEFAULT_SETTINGS, decisions={"annotsv": "D-S20-2"}, consent_ref="c1").allowed  # default setting
    assert not tool_route("annotsv", "worker_e3", settings=other, decisions={"annotsv": "refused"}, consent_ref="c1").allowed
    ok = tool_route("annotsv", "worker_e3", settings=other, decisions={"annotsv": "D-S20-2"}, consent_ref="c1")
    assert ok.allowed and ok.executes is False and ok.default_assumed[0]["label"] == "NON_DEFAULT_ASSUMED"
    svanna = DEFAULT_SETTINGS.with_value("D-S20-3", "worker_non_commercial")
    assert tool_route("svanna", "worker", settings=svanna, decisions={"svanna": "D-S20-3"}).allowed
    decipher = DEFAULT_SETTINGS.with_value("D-S20-5", "agreement_signed")
    assert tool_route("decipher", "worker", settings=decipher, decisions={"decipher": "D-S20-5"}).allowed


def test_annotsv_plan_refuses_by_default_and_points_to_import():
    plan = annotsv_e3_plan()
    assert plan["allowed"] is False and plan["route"] == "import_output" and plan["executes"] is False
    other = DEFAULT_SETTINGS.with_value("D-S20-2", "worker_e3")
    open_plan = annotsv_e3_plan(settings=other, decisions={"annotsv": "D-S20-2"}, consent_ref="c1")
    assert open_plan["allowed"] and open_plan["process"] == "separate" and open_plan["browser"] is False and open_plan["executes"] is False


def test_unknown_tool_or_route_and_denial_wording():
    with pytest.raises(ValueError):
        tool_route("nope", "browser")
    with pytest.raises(ValueError):
        tool_route("annotsv", "nope")
    assert "browser" in ROUTES
    messages = all_denial_messages()
    assert set(messages) == set(TOOLS) and all(messages.values())
    assert scan_object(messages) == []
