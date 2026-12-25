"""AT3: a source that fails, answers oddly or is not stored never becomes silence. Every failure is a typed gap with a reason, and no run raises."""

from __future__ import annotations

import dataclasses
import json
from datetime import date

import pytest
from genoarch_connectors.wire import Response
from genoarch_safety import DailyQuota, ReplayReader, S14Output, rules, screen
from genoarch_safety.fixtures import fixture_for, worked_example_bodies
from genoarch_safety.sources import SOURCES

from .helpers import CLOCK, EMAIL_SHAPED, one_subject_input, reader_for

SUBJECT_INDEX = {"GENE_C": 0, "SYNTHAMIDE": 1, "GENE_D": 2}
PAIRS = sorted(worked_example_bodies())  # (subject name, source key) for every stored answer
GAP_STATUSES = {"NOT_ASSESSABLE", "NOT_ASSESSED_LICENCE", "NOT_ASSESSED_ERROR", "CONFLICT", "NOT_APPLICABLE"}


def fixtures_with(inp, name, key, replacement):
    """All the worked-example fixtures of this one-subject input, with one replaced by `replacement` (a Response) or dropped (None)."""
    out = []
    for (subject, source), (status, body) in sorted(worked_example_bodies().items()):
        if subject != name:
            continue
        fixture = fixture_for(inp, subject, source, status, body)
        if source == key:
            if replacement is None:
                continue
            fixture = dataclasses.replace(fixture, response=replacement)
        out.append(fixture)
    return out


def faulty(name, key, replacement, **changes):
    inp = one_subject_input(SUBJECT_INDEX[name], **changes)
    return screen(inp, reader_for(fixtures_with(inp, name, key, replacement))).outputs[0]


def row_for(out, key):
    return {c.source: c for c in out.coverage}[SOURCES[key].coverage_name]


def check_invariants(out):
    """What must hold after any fault: a valid output, typed gaps, and no assessed row without a pin and rows."""
    assert out.status == "COMPLETED"
    for row in out.coverage:
        if row.status == "ASSESSED":
            assert row.pin and row.n_rows is not None
        else:
            assert row.status in GAP_STATUSES and row.reason and row.message
    gaps = [c.source for c in out.coverage if c.is_gap]
    assert out.handoff.s15.coverage_gaps == gaps
    if not out.flags:
        assert "does not show that" in out.summary.headline and out.summary.n_flags == 0


def body_response(status, payload: bytes, content_type="application/json"):
    return Response(status, (("content-type", content_type),) if payload else (), payload)


# ------------------------------------------------------------ one fault, every source


FAULTS = {
    "http_500": (body_response(500, b""), "NOT_ASSESSED_ERROR", "HTTP 500"),
    "http_429": (body_response(429, b'{"error": "slow down"}'), "NOT_ASSESSED_ERROR", "HTTP 429"),
    "http_404": (body_response(404, b""), "NOT_ASSESSABLE", "The source holds no record for this subject"),
    "empty_body": (body_response(200, b""), "NOT_ASSESSED_ERROR", "The response body could not be read"),
    "not_json": (body_response(200, b"<html>not json</html>", "text/html"), "NOT_ASSESSED_ERROR", "The response body could not be read"),
    "bad_utf8": (body_response(200, b"\xff\xfe\xfa"), "NOT_ASSESSED_ERROR", "The response body could not be read"),
    "json_array": (body_response(200, b"[1, 2, 3]"), "NOT_ASSESSED_ERROR", "The response body could not be read"),
    "json_null": (body_response(200, b"null"), "NOT_ASSESSED_ERROR", "The response body could not be read"),
    "no_envelope": (body_response(200, b"{}"), "NOT_ASSESSABLE", "The response lacks fields the screen reads"),
    "bad_date": (
        body_response(200, json.dumps({"pin": "p", "released": "yesterday", "blocks": {}}).encode()),
        "NOT_ASSESSABLE",
        "The response lacks fields the screen reads",
    ),
    "unknown_state": (
        body_response(200, json.dumps({"pin": "p", "released": "2026-12-23", "state": "maybe", "blocks": {}}).encode()),
        "NOT_ASSESSABLE",
        "The response lacks fields the screen reads",
    ),
    "negative_total": (
        body_response(200, json.dumps({"pin": "p", "released": "2026-12-23", "total_rows": -1, "blocks": {}}).encode()),
        "NOT_ASSESSABLE",
        "The response lacks fields the screen reads",
    ),
    "context_not_object": (
        body_response(200, json.dumps({"pin": "p", "released": "2026-12-23", "context": "x", "blocks": {}}).encode()),
        "NOT_ASSESSABLE",
        "The response lacks fields the screen reads",
    ),
}


@pytest.mark.parametrize("fault", sorted(FAULTS))
@pytest.mark.parametrize("name,key", PAIRS)
def test_every_fault_on_every_source_is_a_typed_gap_and_the_run_still_completes(name, key, fault):
    response, status, reason = FAULTS[fault]
    out = faulty(name, key, response)
    check_invariants(out)
    row = row_for(out, key)
    spec = SOURCES[key]
    if key == "chembl":
        assert row.status == "NOT_ASSESSED_LICENCE"  # the panel is off: the licence gate comes before any read
        return
    if fault == "http_404" and spec.scope == "compound" and key in ("fda_label", "drugsfda", "faers"):
        assert row.status == status
        return
    assert (row.status, row.reason) == (status, reason), (key, fault, row.status, row.reason)
    assert spec.coverage_name in out.handoff.s15.coverage_gaps


def test_a_fault_in_one_source_leaves_the_other_sources_of_the_subject_as_they_were():
    base = faulty("SYNTHAMIDE", "ctgov", None)
    reference = {c.source: c.status for c in base.coverage}
    assert reference[SOURCES["ctgov"].coverage_name] == "NOT_ASSESSED_ERROR"
    from .helpers import worked_result

    good = {c.source: c.status for c in worked_result().outputs[1].coverage}
    assert {k: v for k, v in reference.items() if k != SOURCES["ctgov"].coverage_name} == {k: v for k, v in good.items() if k != SOURCES["ctgov"].coverage_name}
    assert [f.kind for f in base.flags] == ["label_boxed", "rems_submission", "faers_signal", "faers_signal"]


def test_a_faulty_run_still_round_trips_through_the_output_model():
    out = faulty("SYNTHAMIDE", "faers", body_response(500, b""))
    assert S14Output.model_validate(out.to_dict()) == out


def test_a_missing_fixture_is_named_as_missing_not_as_empty():
    out = faulty("GENE_C", "clingen", None)
    row = row_for(out, "clingen")
    assert (row.status, row.reason) == ("NOT_ASSESSED_ERROR", "No stored response for this request (replay)")
    assert "haploinsufficiency" not in [f.kind for f in out.flags]
    assert "ClinGen dosage sensitivity" in out.handoff.s15.coverage_gaps


def test_all_sources_failing_gives_zero_flags_and_nothing_assessed():
    inp = one_subject_input(0)
    out = screen(inp, reader_for([])).outputs[0]
    check_invariants(out)
    assert out.flags == [] and not any(c.status == "ASSESSED" for c in out.coverage)
    assert "0 of" in out.summary.headline and "does not show that GENE_C is safe" in out.summary.headline
    assert out.as_of is None and out.knowledge_asof == "full"  # no as-of date asked: the sources are read as they stand


def test_every_compound_source_failing_still_lists_the_fixed_unreachable_rows():
    inp = one_subject_input(1)
    out = screen(inp, reader_for([])).outputs[0]
    check_invariants(out)
    names = {c.source for c in out.coverage}
    assert {"DailyMed label history", "Non-US regulator labels and adverse-event systems"} <= names


# ------------------------------------------------------------ quota


def make_quota_reader(inp, limit, today):
    from genoarch_connectors import ReplayTransport
    from genoarch_safety.fixtures import build_worked_example_fixtures

    from .helpers import example_input  # noqa: F401

    fixtures = [f for f in build_worked_example_fixtures(inp) if True]
    return ReplayReader(ReplayTransport(fixtures), CLOCK, quota=DailyQuota(limit, today))


def test_the_openfda_quota_makes_the_later_openfda_reads_gaps_named_quota():
    from .helpers import example_input

    inp = example_input()
    reader = make_quota_reader(inp, 2, lambda: date(2026, 12, 23))
    out = screen(inp, reader).outputs[1]
    check_invariants(out)
    quota_rows = [c for c in out.coverage if c.reason == "quota"]
    assert len(quota_rows) == 1 and quota_rows[0].status == "NOT_ASSESSED_ERROR" and quota_rows[0].message == rules.gap_message(quota_rows[0].source, "quota")
    assert row_for(out, "fda_label").status == "ASSESSED" and row_for(out, "drugsfda").status == "ASSESSED"
    assert quota_rows[0].source == SOURCES["faers"].coverage_name and "faers_signal" in [
        f.kind for f in out.flags
    ]  # the Open Targets view is a different source and stays


def test_a_quota_of_zero_is_refused_and_a_new_day_starts_again():
    with pytest.raises(ValueError):
        DailyQuota(0, lambda: date(2026, 12, 23))
    with pytest.raises(ValueError):
        DailyQuota(True, lambda: date(2026, 12, 23))  # type: ignore[arg-type]
    days = [date(2026, 12, 23), date(2026, 12, 23), date(2026, 12, 24)]
    quota = DailyQuota(1, lambda: days.pop(0))
    assert [quota.try_consume(), quota.try_consume(), quota.try_consume()] == [True, False, True]


def test_the_quota_does_not_touch_sources_outside_the_openfda_group():
    from .helpers import example_input

    inp = example_input()
    out = screen(inp, make_quota_reader(inp, 1, lambda: date(2026, 12, 23))).outputs[0]
    assert all(c.reason != "quota" for c in out.coverage)  # a gene screen reads no openFDA source
    assert row_for(out, "ot_target").status == "ASSESSED"


# ------------------------------------------------------------ bad input never reaches a source


def test_an_identifier_shaped_value_is_refused_before_any_request():
    from genoarch_safety.models import S14Input

    data = one_subject_input(0).model_dump(mode="json", exclude_none=True)
    data["subjects"][0]["name"] = "GENE_C"
    data["subjects"][0]["gene"] = {"symbol": EMAIL_SHAPED}
    with pytest.raises(ValueError):
        S14Input.model_validate(data)


def test_a_subject_with_no_public_identifier_is_a_gap_for_each_source_it_would_need():
    inp = one_subject_input(2)
    out = screen(inp, reader_for([])).outputs[0]
    assert all(c.status != "ASSESSED" for c in out.coverage)
