"""genoarch_dag with genoarch_prov: the runner's sink is the provenance log, and a run record becomes a valid run crate."""
import inspect
import json
from pathlib import Path

import pytest
from dag_helpers import GOLDEN, make_runner, req
from genoarch_dag import EMITTED_EVENT_KINDS, EventSink, canonical_json, sha256_hex
from genoarch_dag import worked_example as we
from genoarch_prov import (
    EVENT_KINDS,
    Anchor,
    ProvenanceLog,
    build_run_crate,
    validate_crate_dir,
    validate_run_crate,
    verify_chain,
    write_run_crate,
)
from genoarch_prov import canonical_json as prov_canonical_json
from genoarch_prov import sha256_hex as prov_sha256_hex


@pytest.fixture(scope="module")
def logged(tmp_path_factory):
    path = tmp_path_factory.mktemp("prov") / "provenance.jsonl"
    log = ProvenanceLog(path)
    result = we.run_example(sink=log.append)
    return path, log, result


def test_every_event_kind_that_the_runner_emits_is_accepted_by_the_log():
    assert set(EMITTED_EVENT_KINDS) <= set(EVENT_KINDS)


def test_the_sink_protocol_and_the_log_append_method_have_the_same_keywords():
    sink = inspect.signature(EventSink.__call__).parameters
    append = inspect.signature(ProvenanceLog.append).parameters
    assert [n for n in sink if n not in ("self", "kind")] == [n for n in append if n not in ("self", "kind")]
    assert all(p.kind is inspect.Parameter.KEYWORD_ONLY for n, p in append.items() if n not in ("self", "kind"))


def test_the_hashing_rule_is_the_same_in_both_packages():
    for value in ({"b": 1, "a": [1.0, 2, "x"]}, [], {"é": "ü"}, {"n": None, "t": True}):
        assert canonical_json(value) == prov_canonical_json(value) and sha256_hex(value) == prov_sha256_hex(value)


def test_the_log_of_a_whole_run_verifies_and_matches_the_events_the_runner_produced(logged):
    path, log, result = logged
    report = verify_chain(path, anchor=log.anchor())
    assert report.ok and report.count == log.count == len(result.events) and report.anchor_checked
    stored = log.events()
    assert [e["kind"] for e in stored] == [e["kind"] for e in result.events] and {e["run_id"] for e in stored} == {result.record_dict["run_id"]}
    assert [e["seq"] for e in stored] == list(range(1, len(stored) + 1))


def test_an_edited_deleted_or_inserted_event_in_the_log_of_a_real_run_is_caught(logged, tmp_path):
    path, log, _ = logged
    lines = path.read_text(encoding="utf-8").splitlines()
    edited = json.loads(lines[3])
    edited["detail"] = {**edited["detail"], "tampered": True}
    cases = {
        "edit": lines[:3] + [canonical_json(edited)] + lines[4:],
        "delete": lines[:5] + lines[6:],
        "insert": lines[:5] + [lines[4]] + lines[5:],
        "reorder": lines[:4] + [lines[5], lines[4]] + lines[6:],
    }
    for name, changed in cases.items():
        assert not verify_chain(changed).ok, name
    assert not verify_chain(lines[:-1], anchor=log.anchor()).ok
    assert verify_chain(lines, anchor=Anchor(log.count, log.head_hash)).ok


def test_two_runs_can_share_one_log_and_the_chain_continues(tmp_path):
    path = tmp_path / "two.jsonl"
    first = we.run_example(sink=ProvenanceLog(path).append)
    reopened = ProvenanceLog(path)
    assert reopened.count == len(first.events)
    reg = we.build_registry()
    runner = make_runner(reg, sink=reopened.append)
    runner.run(we.synthetic_request(), case_inputs=we.CASE_INPUTS, pins=we.synthetic_pins())
    assert verify_chain(path).ok and reopened.count == 2 * len(first.events)


def test_the_run_record_exports_as_a_valid_run_crate_and_the_export_is_byte_stable(logged, tmp_path):
    _, log, result = logged
    paths_a = write_run_crate(tmp_path / "a", result.record_dict, events=log.events())
    paths_b = write_run_crate(tmp_path / "b", result.record_dict, events=log.events())
    assert [p.name for p in paths_a] == ["ro-crate-metadata.json", "udp-run-sidecar.json"]
    assert all(a.read_bytes() == b.read_bytes() for a, b in zip(paths_a, paths_b))
    assert validate_crate_dir(tmp_path / "a") == []
    crate, sidecar = build_run_crate(result.record_dict, events=log.events())
    assert validate_run_crate(crate, sidecar) == []


def test_the_crate_keeps_input_hashes_and_case_identifiers_out(logged):
    _, log, result = logged
    crate, sidecar = build_run_crate(result.record_dict, events=log.events())
    text = json.dumps(crate) + json.dumps(sidecar)
    rec = result.record_dict
    local_hashes = list(rec["request"]["case_input_hashes"].values()) + [s["input_hash"] for s in rec["stage_runs"] if s["input_hash"]]
    assert local_hashes and all(h not in text for h in local_hashes)
    assert we.CASE_REF not in text and we.GOVERNANCE_ID not in text


def test_the_crate_lists_the_four_successful_stages_as_actions_and_the_other_two_as_absent(logged):
    _, log, result = logged
    crate, sidecar = build_run_crate(result.record_dict, events=log.events())
    actions = sorted(e["@id"] for e in crate["@graph"] if e.get("@type") == "CreateAction")
    assert actions == ["#act-toy_float_reduce_fsum", "#act-toy_float_reduce_naive", "#act-toy_live_fetch", "#act-toy_permutation_null"]
    assert sorted(a["stage"] for a in sidecar["absent"]) == ["toy_gpu_predict", "toy_lookup_release"]
    assert [w["resource"] for w in sidecar["withheld_pins"]] == ["synthetic_live_api_expired"]


def test_a_crate_for_a_run_without_provenance_events_is_still_valid():
    result = we.run_example()
    crate, sidecar = build_run_crate(result.record_dict)
    assert validate_run_crate(crate, sidecar) == []


def test_a_record_without_any_successful_stage_exports_with_the_stage_listed_as_absent():
    runner = make_runner(we.build_registry())
    rec = runner.run(req(["toy_lookup_release"], asof="2026-11-30"), case_inputs=we.CASE_INPUTS, pins=we.synthetic_pins())
    crate, sidecar = build_run_crate(json.loads(json.dumps(rec.to_dict())))
    assert rec.stage("toy_lookup_release").status.value == "ABSTAINED" and validate_run_crate(crate, sidecar) == []
    assert [a["stage"] for a in sidecar["absent"]] == ["toy_lookup_release"] and sidecar["stages"] == []
    assert not any(e.get("@type") == "CreateAction" for e in crate["@graph"])


PROV_GOLDEN = Path(__file__).resolve().parents[2] / "genoarch_prov" / "tests" / "golden"


@pytest.mark.parametrize("prov_name,dag_name", [
    ("example_run_record.json", "worked_example_run_record.json"), ("example_events.jsonl", "worked_example_events.jsonl"),
])
def test_the_provenance_package_inputs_are_byte_copies_of_the_dag_goldens(prov_name, dag_name):
    assert (PROV_GOLDEN / prov_name).read_bytes() == (GOLDEN / dag_name).read_bytes()


def test_the_provenance_goldens_are_what_the_dag_example_produces_now(logged, tmp_path):
    path, log, result = logged
    assert path.read_bytes() == (PROV_GOLDEN / "example_provenance.jsonl").read_bytes()
    crate_path, sidecar_path = write_run_crate(tmp_path, result.record_dict, events=log.events())
    assert crate_path.read_bytes() == (PROV_GOLDEN / "ro-crate-metadata.json").read_bytes()
    assert sidecar_path.read_bytes() == (PROV_GOLDEN / "udp-run-sidecar.json").read_bytes()
