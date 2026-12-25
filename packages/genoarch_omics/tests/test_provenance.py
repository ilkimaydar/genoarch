"""Provenance events written through genoarch_prov: a verifiable chain, an abstained run is a success, and the same call writes the same bytes."""

from genoarch_omics import STAGE_NAME, emit_provenance, run_s07
from genoarch_prov import ProvenanceLog, verify_chain
from helpers import example_calibration_raw, flat_calibration, load_bundle, load_calibration, single_lane_input

STARTED, FINISHED = "2026-12-25T00:00:00Z", "2026-12-25T00:00:01Z"


def write(tmp_path, out, name="log.jsonl"):
    log = ProvenanceLog(tmp_path / name)
    events = emit_provenance(log, out, run_id="run-syn-0001", started_at=STARTED, finished_at=FINISHED)
    return log, events


def test_partial_run_writes_a_verifiable_chain(tmp_path):
    out = run_s07(load_bundle(), load_calibration(example_calibration_raw()))
    log, events = write(tmp_path, out)
    report = verify_chain(log.path)
    assert report.ok and report.count == 2 and report.problems == ()
    assert [e["kind"] for e in events] == ["stage_started", "stage_succeeded"] and events[1]["output_hash"] == out.output_hash()
    assert events[1]["stage"] == STAGE_NAME == events[0]["stage"] and events[1]["detail"]["verdict"] == "partial"
    assert events[1]["detail"]["abstention_codes"] == ["S07-ABSTAIN-POWER"] and events[1]["detail"]["research_use_only"] is True


def test_abstained_and_skipped_runs_are_not_failures(tmp_path):
    abstained = run_s07(load_bundle(single_lane_input(qc={"dna_rna_concordance": 0.3})), load_calibration(flat_calibration(0.93)))
    skipped_raw = single_lane_input()
    skipped_raw["lanes"] = []
    skipped = run_s07(load_bundle(skipped_raw))
    for index, (out, kind) in enumerate(((abstained, "stage_abstained"), (skipped, "stage_skipped"))):
        log, events = write(tmp_path, out, f"log{index}.jsonl")
        assert events[1]["kind"] == kind and verify_chain(log.path).ok


def test_same_call_writes_the_same_bytes(tmp_path):
    out = run_s07(load_bundle(), load_calibration(example_calibration_raw()))
    first, _ = write(tmp_path, out, "a.jsonl")
    second, _ = write(tmp_path, out, "b.jsonl")
    assert first.path.read_bytes() == second.path.read_bytes()


def test_no_event_carries_a_case_value(tmp_path):
    out = run_s07(load_bundle(), load_calibration(example_calibration_raw()))
    log, _ = write(tmp_path, out)
    text = log.path.read_text(encoding="utf-8")
    for value in ("GENE_A", "chr3:g.50000200G>A", "SYN-0007", "cultured_fibroblast"):
        assert value not in text  # only the verdict, counts, codes, pins and the output hash are logged
