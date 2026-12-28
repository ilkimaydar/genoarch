"""Label history (B12) and the as-of completeness field (IFC04:TH07): the DailyMed adapter, the typed gaps, and the flag that a history adds.

The history response shape is UNVERIFIED (S14 3), so every answer here is a SYNTHETIC fixture in this package's own envelope."""

from __future__ import annotations

import dataclasses
from types import SimpleNamespace

import pytest
from genoarch_connectors import ReplayTransport
from genoarch_connectors.errors import EgressRefusedError
from genoarch_connectors.wire import Response
from genoarch_safety_ext import (
    DailyMedHistoryAdapter,
    HistoryOutcome,
    HistoryReader,
    LabelHistory,
    LabelVersion,
    apply_label_history,
    case_asof_fields,
    screen_ext,
)
from genoarch_safety_ext import fixtures as F
from genoarch_safety_ext.labelhistory import REASON_NO_ROWS, REASON_NOT_ALL_READ, label_set_ids

from .helpers import clock, example_input, run, subject

SET_ID = F.HISTORY_SET_ID


def reader_for(*fixtures):
    return HistoryReader(ReplayTransport(list(fixtures)), clock)


def history(dates=F.HISTORY_DATES, set_id=SET_ID):
    return LabelHistory(
        set_id, "SYNTHETIC history pin", "2026-12-23", tuple(LabelVersion(n, d) for n, d in enumerate(dates, start=1)), "request-ref", "content-ref"
    )


def read_outcome(dates=F.HISTORY_DATES, set_id=SET_ID):
    return HistoryOutcome(set_id, "ASSESSED", "", history(dates, set_id))


def compound_output():
    return subject(run(), "SYNTHAMIDE").output


# --------------------------------------------------------------------------------------------------------------------------------------- the adapter


@pytest.mark.parametrize("bad", ["", "has space", "a/b", "x" * 81, "semi;colon", "ünï"])
def test_the_adapter_refuses_a_set_id_with_an_unexpected_shape(bad):
    with pytest.raises(EgressRefusedError):
        DailyMedHistoryAdapter().build_request(set_id=bad)


def test_the_request_is_a_get_of_the_history_path_with_no_case_data():
    request = DailyMedHistoryAdapter().build_request(set_id=SET_ID)
    assert request.method == "GET" and request.url.endswith("/history.json")
    assert "SYNTH-CASE" not in request.url and "SYNTHAMIDE" not in request.url


# --------------------------------------------------------------------------------------------------------------------------------------- typed gaps


def test_a_history_is_read_from_a_fixture_and_dated_by_as_of():
    outcome = reader_for(F.history_fixture(SET_ID, 200, F.history_body())).read(SET_ID)
    assert outcome.status == "ASSESSED" and [v.version for v in outcome.history.versions] == [1, 2, 3, 4]
    assert len(outcome.history.known_by(None)) == 4
    assert [v.effective_time for v in outcome.history.known_by("2022-01-01")] == ["2019-06-01", "2021-02-15"]
    assert outcome.history.known_by("2018-01-01") == ()


@pytest.mark.parametrize(
    ("status", "body", "expected_status", "expected_reason"),
    [
        (404, None, "NOT_ASSESSABLE", "The source holds no record for this set id"),
        (500, None, "NOT_ASSESSED_ERROR", "HTTP 500"),
        (200, {"pin": "p", "released": "2026-12-23", "blocks": {"history": []}}, "NOT_ASSESSABLE", REASON_NO_ROWS),
        (200, {"pin": "p", "released": "2026-12-23"}, "NOT_ASSESSABLE", "The response lacks fields the screen reads"),
        (200, {"pin": "p", "released": "soon", "blocks": {"history": []}}, "NOT_ASSESSABLE", "The response lacks fields the screen reads"),
        (200, {"pin": "p", "released": "2026-12-23", "blocks": {}}, "NOT_ASSESSABLE", "The response lacks fields the screen reads"),
        (
            200,
            {"pin": "p", "released": "2026-12-23", "blocks": {"history": [{"version": 0, "effective_time": "2020-01-01"}]}},
            "NOT_ASSESSABLE",
            "The response lacks fields the screen reads",
        ),
        (
            200,
            {"pin": "p", "released": "2026-12-23", "blocks": {"history": [{"version": True, "effective_time": "2020-01-01"}]}},
            "NOT_ASSESSABLE",
            "The response lacks fields the screen reads",
        ),
        (
            200,
            {"pin": "p", "released": "2026-12-23", "blocks": {"history": [{"version": 1, "effective_time": "someday"}]}},
            "NOT_ASSESSABLE",
            "The response lacks fields the screen reads",
        ),
    ],
    ids=["not_found", "server_error", "no_rows", "no_blocks", "bad_released", "no_history_block", "version_zero", "version_bool", "bad_date"],
)
def test_every_failure_of_the_history_read_is_a_typed_gap_with_a_reason_and_never_no_change(status, body, expected_status, expected_reason):
    outcome = reader_for(F.history_fixture(SET_ID, status, body)).read(SET_ID)
    assert (outcome.status, outcome.reason, outcome.history) == (expected_status, expected_reason, None)


def test_a_body_that_is_not_json_and_a_set_id_without_a_stored_answer_and_a_refused_id_are_gaps():
    broken = F.history_fixture(SET_ID, 200, F.history_body())
    broken = dataclasses.replace(broken, response=Response(200, (("content-type", "application/json"),), b"{not json"))
    assert reader_for(broken).read(SET_ID).status == "NOT_ASSESSED_ERROR"
    unknown = reader_for(F.history_fixture(SET_ID, 200, F.history_body())).read("SYNTH:SET_UNKNOWN")
    assert (unknown.status, unknown.reason) == ("NOT_ASSESSED_ERROR", "No stored response for this request (replay)")
    refused = reader_for().read("has a space")
    assert (refused.status, refused.reason) == ("NOT_ASSESSED_ERROR", "Request refused by the identifier guard")


def test_label_set_ids_are_distinct_sorted_and_skip_blank_or_malformed_rows():
    readings = [
        SimpleNamespace(blocks={"labels": [{"set_id": " B "}, {"set_id": "A"}, {"set_id": ""}, "x", {"set_id": 5}]}),
        SimpleNamespace(blocks={"labels": [{"set_id": "B"}]}),
        SimpleNamespace(blocks={}),
    ]
    assert label_set_ids(readings) == ["A", "B"]


# --------------------------------------------------------------------------------------------------------------------------- the flag of a history


def test_a_read_history_adds_one_dated_label_change_flag_of_the_class_the_wiring_gave_and_fills_the_gap_row():
    base = compound_output()
    out = apply_label_history(base, [read_outcome()], as_of=None, licence_class="D", retrieved_at="2026-12-23T10:00:00Z")
    added = [f for f in out.flags if f.id not in {b.id for b in base.flags}]
    assert len(added) == 1
    flag = added[0]
    assert (flag.kind, flag.evidence_level, flag.licence_class, flag.persist, flag.id) == ("label_change", "EV1", "D", False, "F06")
    assert (flag.as_of_date, dict(flag.counts)) == ("2026-03-30", {"label_versions": 4})
    assert "the content of the changes is not read from that record" in flag.statement and "4 label versions" in flag.statement
    row = next(c for c in out.coverage if c.source == "DailyMed label history")
    assert (row.status, row.n_rows) == ("ASSESSED", 4)
    assert len(out.resources) == len(base.resources) + 1
    assert out.summary.n_flags == len(base.flags) + 1 and "F06" in out.handoff.s15.flag_ids


def test_class_a_persists_and_the_other_classes_leave_the_output_unchanged():
    base = compound_output()
    kept = [f for f in apply_label_history(base, [read_outcome()], as_of=None, licence_class="A", retrieved_at="t").flags if f.kind == "label_change"]
    assert [f.persist for f in kept] == [True]
    for letter in ("C", "U", "X"):
        assert apply_label_history(base, [read_outcome()], as_of=None, licence_class=letter, retrieved_at="t") is base


def test_no_outcome_and_a_target_subject_leave_the_output_unchanged():
    base = compound_output()
    assert apply_label_history(base, [], as_of=None, licence_class="D", retrieved_at="t") is base
    target = subject(run(), "GENE_C").output
    assert apply_label_history(target, [read_outcome()], as_of=None, licence_class="D", retrieved_at="t") is target


def test_as_of_counts_only_the_versions_that_existed_and_a_date_before_all_of_them_adds_no_flag():
    base = compound_output()
    mid = apply_label_history(base, [read_outcome()], as_of="2022-01-01", licence_class="D", retrieved_at="t")
    flag = next(f for f in mid.flags if f.kind == "label_change")
    assert (flag.as_of_date, dict(flag.counts), "2 label versions" in flag.statement) == ("2021-02-15", {"label_versions": 2}, True)
    early = apply_label_history(base, [read_outcome()], as_of="2018-01-01", licence_class="D", retrieved_at="t")
    assert len(early.flags) == len(base.flags)


def test_a_failed_read_is_a_gap_row_and_a_partly_failed_set_says_not_all_were_read_while_the_good_ones_still_count():
    base = compound_output()
    failed = HistoryOutcome("SYNTH:SET_2", "NOT_ASSESSED_ERROR", "HTTP 500")
    single = apply_label_history(base, [failed], as_of=None, licence_class="D", retrieved_at="t")
    row = next(c for c in single.coverage if c.source == "DailyMed label history")
    assert (row.status, row.reason) == ("NOT_ASSESSED_ERROR", "HTTP 500") and len(single.flags) == len(base.flags)
    mixed = apply_label_history(base, [read_outcome(), failed], as_of=None, licence_class="D", retrieved_at="t")
    row = next(c for c in mixed.coverage if c.source == "DailyMed label history")
    assert (row.status, row.reason) == ("NOT_ASSESSED_ERROR", REASON_NOT_ALL_READ) and len(mixed.flags) == len(base.flags) + 1
    two = apply_label_history(base, [read_outcome(), read_outcome(set_id="SYNTH:SET_2")], as_of=None, licence_class="D", retrieved_at="t")
    assert [f.id for f in two.flags if f.kind == "label_change"] == ["F06", "F07"]


# --------------------------------------------------------------------------------------------------------------------------- as-of fields (TH07)


def test_the_case_date_and_the_completeness_value_travel_in_separate_fields():
    result = run()
    assert case_asof_fields(subject(result, "GENE_C").output) == {"knowledge_asof": None, "knowledge_completeness": "full"}
    inp = example_input().model_copy(update={"as_of": "2022-01-01"})
    dated = run(inp=inp)
    seen = {s.name: s.blocks["asof"] for s in dated.subjects}
    assert all(v["knowledge_asof"] == "2022-01-01" for v in seen.values())
    assert {v["knowledge_completeness"] for v in seen.values()} <= {"full", "partial", "not_reproducible"}
    assert seen["GENE_C"]["knowledge_completeness"] == "not_reproducible" and seen["SYNTHAMIDE"]["knowledge_completeness"] == "partial"


def test_the_history_is_read_only_for_set_ids_that_the_label_read_found():
    from genoarch_safety_ext import Settings

    result = run(Settings(licence_authority="spec"))
    block = subject(result, "SYNTHAMIDE").blocks["label_history"]
    assert (block["read"], block["set_ids"], block["assessed"], block["gaps"]) == (True, 1, 1, [])
    early = run(Settings(licence_authority="spec"), inp=example_input().model_copy(update={"as_of": "2022-01-01"}))
    assert "label_history" not in subject(early, "SYNTHAMIDE").blocks  # no label was visible at that date, so no set id was known


def test_without_a_transport_no_history_is_read_and_the_gap_row_stays():
    from genoarch_safety import ReplayReader
    from genoarch_safety_ext import Settings

    from .helpers import coverage_status, seed_register

    inp = example_input()
    transport = ReplayTransport(F.build_fixtures(inp))
    result = screen_ext(inp, ReplayReader(transport, clock), clock=clock, register=seed_register(), settings=Settings(licence_authority="spec"))
    assert "label_history" not in subject(result, "SYNTHAMIDE").blocks
    assert coverage_status(result, "SYNTHAMIDE")["DailyMed label history"] != "ASSESSED"
