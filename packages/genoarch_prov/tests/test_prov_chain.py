"""The hash-chained JSONL log: appending, validating events before they are written, reopening, and the report types."""
import json

import pytest
from genoarch_prov import (
    A10_EVENT_KINDS,
    EVENT_FIELDS,
    EVENT_KINDS,
    GENESIS_HASH,
    SF6_EVENT_KINDS,
    Anchor,
    ChainCorruptError,
    ChainProblem,
    ChainReport,
    EventRejected,
    ProvenanceLog,
    canonical_json,
    event_hash,
    load_verified,
    read_events,
    sensitive_paths,
    verify_chain,
    verify_events,
)
from prov_helpers import RUN_ID, check_golden, example_chain, fill, lines_of

AT = "2026-12-23T10:00:00.000Z"
EMAIL = "person" + "@" + "example.invalid"  # built at run time so that no address is written in this file
TOKEN = "gh" + "p_" + "A" * 30


def nested(depth: int) -> dict:
    """A dictionary nested ``depth`` levels deep."""
    value: dict = {}
    for _ in range(depth):
        value = {"a": value}
    return value


@pytest.fixture
def log(tmp_path):
    return ProvenanceLog(tmp_path / "prov.jsonl")


def test_the_first_event_starts_the_chain_at_the_genesis_hash(log):
    event = log.append("run_started", run_id=RUN_ID, at=AT)
    assert event["seq"] == 1 and event["prev_hash"] == GENESIS_HASH == "0" * 64
    assert event["hash"] == event_hash({k: v for k, v in event.items() if k != "hash"}) and len(event["hash"]) == 64


def test_each_event_links_to_the_one_before_and_the_file_holds_canonical_lines(log):
    first, second = fill(log, 2)
    assert second["seq"] == 2 and second["prev_hash"] == first["hash"] and log.count == 2 and log.head_hash == second["hash"]
    lines = lines_of(log.path)
    assert len(lines) == 2 and all(canonical_json(json.loads(line)) == line for line in lines)
    assert log.path.read_bytes().endswith(b"\n") and b"\r" not in log.path.read_bytes()


def test_an_event_has_exactly_the_documented_fields_with_empty_defaults(log):
    event = log.append("run_started", run_id=RUN_ID, at=AT)
    assert list(sorted(event)) == sorted(EVENT_FIELDS)
    assert (event["stage"], event["activity"], event["agent"], event["used"], event["generated"], event["params_hash"], event["output_hash"],
            event["duration_ms"], event["detail"]) == (None, None, None, [], [], None, None, None, {})


def test_every_field_is_stored_as_given(log):
    event = log.append("stage_succeeded", run_id=RUN_ID, at="2026-12-23T10:00:01.250Z", stage="stage_a", activity="stage_a",
                       agent={"software": "x", "version": "1"}, used=[{"artifact": "a", "hash": "a" * 64}], generated=[{"artifact": "b", "hash": "b" * 64}],
                       params_hash="c" * 64, output_hash="d" * 64, duration_ms=12, detail={"n": 1})
    assert event["agent"] == {"software": "x", "version": "1"} and event["used"][0]["hash"] == "a" * 64 and event["duration_ms"] == 12
    assert event["params_hash"] == "c" * 64 and event["output_hash"] == "d" * 64 and log.events() == [event]


def test_an_empty_log_has_the_genesis_head_and_verifies(log):
    assert (log.count, log.head_hash, log.events()) == (0, GENESIS_HASH, []) and log.anchor() == Anchor(0, GENESIS_HASH)
    assert not log.path.exists()


def test_the_anchor_follows_the_log(log):
    events = fill(log, 4)
    assert log.anchor() == Anchor(4, events[-1]["hash"]) and isinstance(log.anchor(), tuple)


def test_reopening_a_log_continues_the_chain(tmp_path):
    path = tmp_path / "p.jsonl"
    first = fill(ProvenanceLog(path), 3)
    reopened = ProvenanceLog(path)
    assert (reopened.count, reopened.head_hash) == (3, first[-1]["hash"])
    more = reopened.append("run_finished", run_id=RUN_ID, at=AT)
    assert more["seq"] == 4 and more["prev_hash"] == first[-1]["hash"] and verify_chain(path).ok


def test_the_chain_is_deterministic(tmp_path):
    heads = []
    for name in ("a", "b"):
        log = ProvenanceLog(tmp_path / f"{name}.jsonl")
        fill(log, 5)
        heads.append(log.head_hash)
    assert heads[0] == heads[1]
    other = ProvenanceLog(tmp_path / "c.jsonl")
    other.append("run_started", run_id=RUN_ID, at="2026-12-23T10:00:01.000Z")
    assert other.head_hash != ProvenanceLog(tmp_path / "d.jsonl").append("run_started", run_id=RUN_ID, at=AT)["hash"]


@pytest.mark.parametrize("kind", EVENT_KINDS)
def test_every_known_kind_is_accepted(log, kind):
    assert log.append(kind, run_id=RUN_ID, at=AT)["kind"] == kind


def test_the_kind_lists_are_the_a10_kinds_then_the_sf6_additions():
    assert len(A10_EVENT_KINDS) == 14 and len(SF6_EVENT_KINDS) == 7 and EVENT_KINDS == A10_EVENT_KINDS + SF6_EVENT_KINDS
    assert len(set(EVENT_KINDS)) == 21 and EVENT_FIELDS[0] == "seq" and EVENT_FIELDS[-2:] == ("prev_hash", "hash")


@pytest.mark.parametrize("fields", [
    {"kind": "stage_teleported"}, {"kind": ""}, {"kind": None},
    {"run_id": ""}, {"run_id": "has space"}, {"run_id": "x" * 129}, {"run_id": "_leading"}, {"run_id": None}, {"run_id": "run_ok\n"},
    {"at": "2026-12-23"}, {"at": "2026-12-23T10:00:00"}, {"at": "2026-12-23t10:00:00Z"}, {"at": "2026-12-23T10:00:00.1234567Z"}, {"at": None},
    {"at": "2026-12-23T10:00:00Z\n"}, {"at": "2026-13-45T25:61:61Z"}, {"at": "2026-02-30T10:00:00Z"}, {"at": "2026-12-23T24:00:00Z"},
    {"at": "2026-12-23T10:00:60Z"}, {"at": "0000-01-01T00:00:00Z"}, {"at": "\u0662\u0660\u0662\u0666-12-23T10:00:00Z"},
    {"detail": nested(70)},
    {"stage": "Stage"}, {"stage": "1stage"}, {"stage": "has-dash"}, {"stage": ""}, {"stage": "s" * 64}, {"stage": 5},
    {"params_hash": "ABC"}, {"params_hash": "a" * 63}, {"output_hash": "g" * 64}, {"output_hash": 5},
    {"duration_ms": -1}, {"duration_ms": True}, {"duration_ms": 1.5}, {"duration_ms": "5"},
    {"detail": {"note": EMAIL}}, {"agent": {"who": EMAIL}}, {"activity": EMAIL}, {"used": [{"artifact": TOKEN}]}, {"generated": [{"x": [TOKEN]}]},
    {"detail": {"bad": {1, 2}}}, {"detail": {"bad": float("nan")}}, {"detail": {1: "non-string key"}}, {"detail": {EMAIL: 1}},
    {"activity": 5}, {"activity": ["stage"]}, {"agent": 5}, {"agent": ["x"]}, {"agent": "software"}, {"detail": 5}, {"detail": ["x"]}, {"detail": "ab"},
    {"used": "abc"}, {"used": {"a": 1}}, {"used": 5}, {"generated": "abc"}, {"generated": {"a": 1}}, {"generated": 5},
])
def test_an_invalid_event_is_rejected_and_nothing_is_written(log, fields):
    args = {"kind": "run_started", "run_id": RUN_ID, "at": AT, **fields}
    kind = args.pop("kind")
    with pytest.raises(EventRejected):
        log.append(kind, **args)
    assert log.count == 0 and log.head_hash == GENESIS_HASH and not log.path.exists()


def test_a_rejected_event_leaves_an_existing_log_unchanged(log):
    fill(log, 2)
    before = log.path.read_bytes()
    with pytest.raises(EventRejected):
        log.append("run_started", run_id=RUN_ID, at=AT, detail={"note": EMAIL})
    assert log.path.read_bytes() == before and log.count == 2 and verify_chain(log.path).ok


def test_fractional_seconds_of_one_to_six_digits_are_accepted(log):
    for digits in ("1", "12", "123", "1234", "12345", "123456"):
        log.append("run_started", run_id=RUN_ID, at=f"2026-12-23T10:00:00.{digits}Z")
    assert log.count == 6 and log.append("run_started", run_id=RUN_ID, at="2026-12-23T10:00:00Z")["seq"] == 7


def test_sensitive_paths_finds_nested_strings_and_keys():
    found = sensitive_paths({"a": [{"b": EMAIL}], "c": {TOKEN: 1}, "d": "fine"})
    assert found == ["$.a[0].b", "$.c.<key>"] and sensitive_paths({"x": "a@b"}) == [] and sensitive_paths(5) == []


def test_a_corrupted_file_cannot_be_opened_for_appending(tmp_path):
    path = tmp_path / "p.jsonl"
    fill(ProvenanceLog(path), 3)
    lines = lines_of(path)
    path.write_text("\n".join([lines[0], lines[2]]) + "\n", encoding="utf-8")
    before = path.read_bytes()
    with pytest.raises(ChainCorruptError) as caught:
        ProvenanceLog(path)
    assert "PREV_HASH_MISMATCH" in str(caught.value) and caught.value.report.ok is False and path.read_bytes() == before


def test_verify_chain_takes_a_path_a_string_path_or_lines(log):
    fill(log, 3)
    lines = lines_of(log.path)
    assert verify_chain(log.path).ok and verify_chain(str(log.path)).ok and verify_chain(lines).ok and verify_chain(iter(lines)).count == 3


def test_verify_events_checks_content_and_links_of_parsed_events(log):
    events = fill(log, 4)
    assert verify_events(events).ok and verify_events(events, anchor=log.anchor()).ok
    changed = [dict(e) for e in events]
    changed[1]["detail"] = {"i": 99}
    assert verify_events(changed).codes() == ["HASH_MISMATCH"] and not verify_events(events[:-1], anchor=log.anchor()).ok
    assert verify_events([{"seq": 1, "bad": {1, 2}}]).codes() == ["MALFORMED_LINE"]


def test_read_events_and_load_verified(log):
    events = fill(log, 3)
    assert read_events(log.path) == events == load_verified(log.path) == load_verified(log.path, anchor=log.anchor())
    log.path.write_text(log.path.read_text(encoding="utf-8").replace('"i":1', '"i":7'), encoding="utf-8")
    with pytest.raises(ChainCorruptError):
        load_verified(log.path)
    assert len(read_events(log.path)) == 3  # reading without verifying still works


def test_an_empty_file_verifies_with_zero_events_and_the_empty_anchor(tmp_path):
    path = tmp_path / "empty.jsonl"
    path.write_text("", encoding="utf-8")
    report = verify_chain(path, anchor=Anchor(0, GENESIS_HASH))
    assert report.ok and report.count == 0 and report.head_hash == GENESIS_HASH and report.anchor_checked
    assert not verify_chain(path, anchor=Anchor(1, "a" * 64)).ok and ProvenanceLog(path).count == 0


def test_reports_serialise_and_list_distinct_sorted_codes():
    problem = ChainProblem("HASH_MISMATCH", 3, 3, "edited")
    report = ChainReport(False, 5, "a" * 64, (problem, ChainProblem("BAD_SEQ", 4, 4, "x"), ChainProblem("BAD_SEQ", 5, 5, "y")), False)
    assert report.codes() == ["BAD_SEQ", "HASH_MISMATCH"] and problem.to_dict() == {"code": "HASH_MISMATCH", "line_no": 3, "seq": 3, "message": "edited"}
    assert report.to_dict()["problems"][0] == problem.to_dict() and report.to_dict()["ok"] is False and json.dumps(report.to_dict())


def test_the_kinds_argument_lets_a_caller_narrow_what_is_accepted(log):
    fill(log, 3)
    assert verify_chain(log.path, kinds=("run_started", "stage_started", "credits_reserved", "stage_succeeded", "credits_settled", "stage_failed",
                                         "run_finished")).ok
    assert verify_chain(log.path, kinds=("run_started",)).codes() == ["UNKNOWN_KIND"]


def test_golden_chained_log_of_the_worked_example(tmp_path):
    log, chained = example_chain(tmp_path / "prov.jsonl")
    check_golden("example_provenance.jsonl", log.path.read_text(encoding="utf-8"))
    assert verify_chain(log.path, anchor=log.anchor()).ok and len(chained) == 30 and chained[0]["prev_hash"] == GENESIS_HASH


def test_the_first_append_creates_missing_parent_directories(tmp_path):
    log = ProvenanceLog(tmp_path / "a" / "b" / "prov.jsonl")
    log.append("run_started", run_id=RUN_ID, at=AT)
    assert log.path.exists() and verify_chain(log.path, anchor=log.anchor()).ok
