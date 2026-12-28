"""ReplayTransport (no network fallback) and RecordingTransport (planned requests only, no overwrite, safe headers)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from conn_helpers import FIXTURES_DIR, all_fixture_files, fixed_clock, replay_all
from genoarch_connectors.errors import FixtureFormatError, FixtureMissingError
from genoarch_connectors.fixtures_io import RECORDED, SYNTHETIC, Fixture, load_fixture
from genoarch_connectors.transports import RecordingPlan, RecordingTransport, ReplayTransport
from genoarch_connectors.wire import Response, make_request, request_key

REQUEST = make_request(
    "GET", "https://www.ebi.ac.uk/europepmc/webservices/rest/search", params={"query": "FBN1", "format": "json"}, headers={"accept": "application/json"}
)
SEARCH_BODY = json.dumps(
    {
        "version": "6.9",
        "hitCount": 1,
        "resultList": {"result": [{"id": "1", "source": "MED", "title": "T", "abstractText": "an abstract that must not be stored"}]},
    }
).encode()


class StubTransport:
    """Answers every request with one prepared response and remembers what it was asked."""

    def __init__(self, response: Response) -> None:
        self.response = response
        self.requests: list = []

    def send(self, request):
        self.requests.append(request)
        return self.response


def plan(**overrides) -> RecordingPlan:
    values = {
        "fixture_id": "demo_search",
        "adapter": "europepmc.search",
        "file_name": "RECORDED_demo_search.json",
        "note": "a test recording",
        "redactions": ("europepmc_json",),
    }
    values.update(overrides)
    return RecordingPlan(**values)


# ----- replay ------------------------------------------------------------------------------------------------------------


def test_replay_serves_the_stored_response_and_marks_its_origin() -> None:
    transport = replay_all()
    recorded = next(f for f in all_fixture_files() if f.kind == RECORDED)
    synthetic = next(f for f in all_fixture_files() if f.kind == SYNTHETIC)
    assert transport.send(recorded.request).origin == "replay:RECORDED:2026-12-23"
    assert transport.send(synthetic.request).origin == "replay:SYNTHETIC"
    assert transport.send(recorded.request).body == recorded.response.body


def test_replay_of_an_unknown_request_raises_and_has_no_network_fallback() -> None:
    transport = replay_all()
    with pytest.raises(FixtureMissingError):
        transport.send(make_request("GET", "https://www.ebi.ac.uk/europepmc/webservices/rest/search", params={"query": "no such fixture"}))


def test_the_missing_fixture_message_names_the_url_and_key_but_no_query_values() -> None:
    transport = replay_all()
    with pytest.raises(FixtureMissingError) as raised:
        transport.send(make_request("GET", "https://www.ebi.ac.uk/europepmc/webservices/rest/search", params={"query": "a-private-query"}))
    text = str(raised.value)
    assert "a-private-query" not in text and "?" not in text and "rk1:" in text


def test_a_missing_fixture_error_is_a_lookup_error() -> None:
    assert issubclass(FixtureMissingError, LookupError)


def test_replay_remembers_which_keys_it_served() -> None:
    transport = replay_all()
    fixture = all_fixture_files()[0]
    transport.send(fixture.request)
    transport.send(fixture.request)
    assert transport.served == [fixture.key, fixture.key]


def test_replay_refuses_two_fixtures_with_the_same_request_key() -> None:
    fixture = all_fixture_files()[0]
    with pytest.raises(FixtureFormatError, match="same request key"):
        ReplayTransport([fixture, fixture])


def test_replay_from_directory_holds_one_entry_per_loaded_fixture() -> None:
    transport = ReplayTransport.from_directory(FIXTURES_DIR)
    assert len(transport) == len(all_fixture_files())


def test_replay_does_not_care_about_secret_parameters() -> None:
    fixture = next(f for f in all_fixture_files() if f.adapter == "ncbi.esearch")
    keyed = make_request(
        fixture.request.method, fixture.request.url, params=fixture.request.params, headers=fixture.request.headers, secret_params={"api_key": "SECRETVALUE123"}
    )
    assert replay_all().send(keyed).status == 200


# ----- recording ---------------------------------------------------------------------------------------------------------


def test_recording_refuses_a_request_that_is_not_in_the_plan_and_sends_nothing() -> None:
    inner = StubTransport(Response(200, (), SEARCH_BODY))
    recorder = RecordingTransport(inner, {}, clock=fixed_clock)
    with pytest.raises(FixtureMissingError):
        recorder.send(REQUEST)
    assert inner.requests == []


def test_recording_stores_a_recorded_fixture_with_redactions_and_returns_the_live_response_unchanged() -> None:
    inner = StubTransport(Response(200, (("content-type", "application/json"), ("set-cookie", "a=b"), ("date", "now")), SEARCH_BODY))
    recorder = RecordingTransport(inner, {request_key(REQUEST): plan()}, clock=fixed_clock)
    returned = recorder.send(REQUEST)
    assert returned.body == SEARCH_BODY  # the caller still sees the full response
    (fixture,) = recorder.fixtures
    assert fixture.kind == RECORDED and fixture.header["recorded_on"] == "2026-12-23"
    assert b"abstract" not in fixture.response.body.lower()
    assert fixture.response.headers == (("content-type", "application/json"),)
    assert fixture.key == request_key(REQUEST)


def test_recording_uses_the_injected_clock_in_utc() -> None:
    late = datetime(2026, 12, 23, 23, 30, tzinfo=timezone.utc).astimezone(timezone.utc)
    recorder = RecordingTransport(StubTransport(Response(200, (), SEARCH_BODY)), {request_key(REQUEST): plan()}, clock=lambda: late)
    recorder.send(REQUEST)
    assert recorder.fixtures[0].header["recorded_on"] == "2026-12-23"


def test_recording_writes_a_file_only_when_an_output_folder_is_given(tmp_path: Path) -> None:
    quiet = RecordingTransport(StubTransport(Response(200, (), SEARCH_BODY)), {request_key(REQUEST): plan()}, clock=fixed_clock)
    quiet.send(REQUEST)
    assert list(tmp_path.iterdir()) == []
    writing = RecordingTransport(
        StubTransport(Response(200, (), SEARCH_BODY)), {request_key(REQUEST): plan()}, clock=fixed_clock, out_dir=tmp_path / "recorded"
    )
    writing.send(REQUEST)
    loaded = load_fixture(tmp_path / "recorded" / "RECORDED_demo_search.json")
    assert loaded.kind == RECORDED and loaded.key == request_key(REQUEST)
    assert b"abstract" not in loaded.response.body.lower()


def test_recording_never_replaces_an_existing_file_unless_told_to(tmp_path: Path) -> None:
    target = tmp_path / "recorded" / "RECORDED_demo_search.json"
    first = RecordingTransport(StubTransport(Response(200, (), SEARCH_BODY)), {request_key(REQUEST): plan()}, clock=fixed_clock, out_dir=tmp_path / "recorded")
    first.send(REQUEST)
    before = target.read_text(encoding="utf-8")
    changed = json.dumps({"version": "7.0", "hitCount": 5, "resultList": {"result": []}}).encode()
    second = RecordingTransport(StubTransport(Response(200, (), changed)), {request_key(REQUEST): plan()}, clock=fixed_clock, out_dir=tmp_path / "recorded")
    with pytest.raises(FixtureFormatError, match="exists"):
        second.send(REQUEST)
    assert target.read_text(encoding="utf-8") == before
    third = RecordingTransport(
        StubTransport(Response(200, (), changed)), {request_key(REQUEST): plan()}, clock=fixed_clock, out_dir=tmp_path / "recorded", overwrite=True
    )
    third.send(REQUEST)
    assert json.loads(load_fixture(target).response.body)["hitCount"] == 5


def test_recording_a_request_with_a_secret_stores_no_secret(tmp_path: Path) -> None:
    keyed = make_request("GET", REQUEST.url, params=REQUEST.params, headers=REQUEST.headers, secret_params={"api_key": "SECRETVALUE123"})
    recorder = RecordingTransport(StubTransport(Response(200, (), SEARCH_BODY)), {request_key(keyed): plan()}, clock=fixed_clock, out_dir=tmp_path)
    recorder.send(keyed)
    text = (tmp_path / "RECORDED_demo_search.json").read_text(encoding="utf-8")
    assert "SECRETVALUE123" not in text and "api_key" not in text


def test_recording_passes_a_non_200_response_back_without_redaction() -> None:
    inner = StubTransport(Response(503, (), b"busy"))
    recorder = RecordingTransport(inner, {request_key(REQUEST): plan(redactions=("europepmc_json",))}, clock=fixed_clock)
    assert recorder.send(REQUEST).status == 503
    assert recorder.fixtures[0].response.body == b"busy"


def test_recording_with_an_unknown_redaction_fails_loudly() -> None:
    recorder = RecordingTransport(StubTransport(Response(200, (), SEARCH_BODY)), {request_key(REQUEST): plan(redactions=("nope",))}, clock=fixed_clock)
    with pytest.raises(FixtureFormatError, match="unknown redaction"):
        recorder.send(REQUEST)


def test_recorded_fixture_header_carries_the_note_the_redactions_and_the_plan_sections() -> None:
    recorder = RecordingTransport(StubTransport(Response(200, (), SEARCH_BODY)), {request_key(REQUEST): plan(plan_sections=("A4 2.9",))}, clock=fixed_clock)
    recorder.send(REQUEST)
    header = recorder.fixtures[0].header
    assert header["note"] == "a test recording" and header["redactions"] == ["europepmc_json"] and header["plan_sections"] == ["A4 2.9"]
    assert isinstance(recorder.fixtures[0], Fixture)
