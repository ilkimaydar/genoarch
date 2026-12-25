"""S01-03: the provenance stamp, the as-of guard and the events of the genoarch_prov log."""
import hashlib
from datetime import date

import pytest
from ext_helpers import REGISTRY, SHA, flat_calibration, make_input
from genoarch_phenotyping import Gate, LexicalProposer, Normaliser
from genoarch_phenotyping_ext import (
    AsOfViolationError,
    ProvenanceError,
    ReleaseInfo,
    build_provenance,
    check_index_asof,
    file_sha256,
    record_run,
    release_tag,
    releases_behind,
    run_step1,
    stage_event_calls,
)
from genoarch_prov import ProvenanceLog, sensitive_paths, verify_chain


def test_a_release_tag_gets_one_leading_v():
    assert release_tag("2026-09-01") == "v2026-09-01" and release_tag("v2026-09-01") == "v2026-09-01"


def test_the_stamp_reads_the_releases_from_the_index(mini_engine):
    stamp, check = build_provenance(mini_engine, index_sha256=SHA, as_of=date(2026, 2, 15))
    assert (stamp.ontology_release, stamp.annotation_release, stamp.engine) == ("v2026-01-01", "2026-01-01", "0.1.0")
    assert stamp.calibration_run_id is None and stamp.releases_behind is None and check == "not_checked"
    assert stamp.models == {"lexical_matcher": "lexical-rules-1"} and stamp.as_of_date == "2026-02-15"


def test_a_registry_gives_releases_behind_and_checks_the_date(mini_engine):
    stamp, check = build_provenance(mini_engine, index_sha256=SHA, as_of=date(2026, 2, 15), registry=REGISTRY)
    assert stamp.releases_behind == 1 and check == "checked"  # v2026-02-01 is newer; v2026-03-01 is after the as-of date


def test_releases_behind_counts_only_releases_on_or_before_the_reference_day():
    assert releases_behind(REGISTRY, "v2026-01-01", date(2026, 2, 1)) == 1  # the day itself counts
    assert releases_behind(REGISTRY, "v2026-01-01", date(2026, 1, 31)) == 0
    assert releases_behind(REGISTRY, "v2026-01-01", date(2027, 1, 1)) == 2
    assert releases_behind(REGISTRY, "v2026-03-01", date(2027, 1, 1)) == 0


def test_an_index_published_after_the_as_of_date_is_refused():
    with pytest.raises(AsOfViolationError):
        check_index_asof(REGISTRY, "v2026-02-01", date(2026, 1, 31))
    check_index_asof(REGISTRY, "v2026-02-01", date(2026, 2, 1))  # on the day is allowed (on or before)


def test_the_guard_runs_inside_the_stamp(mini_engine):
    with pytest.raises(AsOfViolationError):
        build_provenance(mini_engine, index_sha256=SHA, as_of=date(2025, 12, 31), registry=REGISTRY)


def test_a_registry_without_the_index_release_is_a_configuration_error(mini_engine):
    with pytest.raises(ProvenanceError):
        build_provenance(mini_engine, index_sha256=SHA, as_of=date(2026, 2, 15), registry=[ReleaseInfo("v2020-01-01", date(2020, 1, 1))])
    with pytest.raises(ProvenanceError):
        releases_behind([*REGISTRY, ReleaseInfo("v2026-01-01", date(2026, 1, 2))], "v2026-01-01", date(2026, 3, 1))


def test_the_calibration_run_is_stamped_when_one_is_in_use(mini_engine):
    stamp, _ = build_provenance(mini_engine, index_sha256=SHA, as_of=date(2026, 2, 15), calibration=flat_calibration(run_id="SYNTHETIC-RUN-7"))
    assert stamp.calibration_run_id == "SYNTHETIC-RUN-7"


def test_model_revisions_can_be_set(mini_engine):
    stamp, _ = build_provenance(mini_engine, index_sha256=SHA, as_of=date(2026, 2, 15), models={"lexical_matcher": "r2", "verifier": "rev-abc"})
    assert stamp.models == {"lexical_matcher": "r2", "verifier": "rev-abc"}


def test_a_missing_annotation_release_must_be_given(mini_engine, monkeypatch):
    monkeypatch.setitem(mini_engine.kb.meta, "annotation_header", {})
    with pytest.raises(ProvenanceError):
        build_provenance(mini_engine, index_sha256=SHA, as_of=date(2026, 2, 15))
    stamp, _ = build_provenance(mini_engine, index_sha256=SHA, as_of=date(2026, 2, 15), annotation_release="2026-01-02")
    assert stamp.annotation_release == "2026-01-02"


def test_the_file_digest_is_the_sha256_of_the_bytes(tmp_path):
    path = tmp_path / "blob.bin"
    path.write_bytes(b"synthetic bytes" * 100_000)
    assert file_sha256(path) == hashlib.sha256(path.read_bytes()).hexdigest()


def finished(mini_engine, mini_index_path, **kwargs):
    inp = make_input()
    return run_step1(
        inp, engine=mini_engine, proposer=LexicalProposer.from_kb(mini_engine.kb), normaliser=Normaliser(mini_engine), gate=Gate(flat_calibration()),
        index_sha256=file_sha256(mini_index_path), registry=REGISTRY, **kwargs,
    ).output


def test_every_result_carries_the_stamp(mini_engine, mini_index_path):
    out = finished(mini_engine, mini_index_path)
    assert out.provenance.index_sha256 == file_sha256(mini_index_path) and out.provenance.releases_behind == 1
    assert out.to_dict()["provenance"]["calibration_run_id"] == "SYNTHETIC-TEST-CALIBRATION"


def test_the_run_is_written_as_two_chained_events(mini_engine, mini_index_path, tmp_path):
    out = finished(mini_engine, mini_index_path)
    log = ProvenanceLog(tmp_path / "prov.jsonl")
    events = record_run(log, out, run_id="run_synth_1", started_at="2026-02-15T10:00:00Z", finished_at="2026-02-15T10:00:02Z")
    assert [e["kind"] for e in events] == ["stage_started", "stage_succeeded"] and events[1]["stage"] == "s01"
    assert verify_chain(log.path).ok and events[1]["params_hash"] == out.run.input_digest
    assert events[1]["detail"]["provenance"] == out.provenance.to_dict() and len(events[1]["output_hash"]) == 64


def test_an_abstaining_run_is_an_abstained_event(mini_engine, mini_index_path, tmp_path):
    out = finished(mini_engine, mini_index_path, flags=["approximate_as_of"]).model_copy()
    calls = stage_event_calls(out, run_id="run_synth_2", started_at="2026-02-15T10:00:00Z", finished_at="2026-02-15T10:00:01Z")
    assert calls[1][0] == ("stage_succeeded" if out.s1d.verdict == "proceed" else "stage_abstained")
    assert calls[1][1]["detail"]["flags"] == ["approximate_as_of"]


def test_the_events_hold_nothing_that_looks_like_a_secret_or_an_address(mini_engine, mini_index_path):
    out = finished(mini_engine, mini_index_path)
    for _kind, kwargs in stage_event_calls(out, run_id="run_synth_3", started_at="2026-02-15T10:00:00Z", finished_at="2026-02-15T10:00:01Z"):
        assert sensitive_paths(kwargs) == []
