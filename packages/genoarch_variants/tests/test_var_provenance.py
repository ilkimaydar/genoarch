"""Provenance events written with genoarch_prov (A10 section 3.3) hold counts and codes only, form a valid chain and are written after the egress screen."""

import json

import pytest
from genoarch_prov import ProvenanceLog, verify_chain
from genoarch_variants import Declared, EgressViolation, run_s02
from var_helpers import AT, TRIO, bundle, example_text, run_example


def events_of(tmp_path, name, **kw):
    log = ProvenanceLog(tmp_path / "events.jsonl")
    run = run_example(name, log=log, **kw)
    return run, log, (tmp_path / "events.jsonl")


def test_a_passing_run_writes_started_succeeded_and_emitted(tmp_path):
    run, log, path = events_of(tmp_path, "synthetic_single_grch38.vcf")
    kinds = [e["kind"] for e in log.events()]
    assert kinds == ["stage_started", "stage_succeeded", "report_emitted"]
    assert verify_chain(path).ok is True
    done = log.events()[1]
    assert done["stage"] == "variant_ingest_qc" and done["detail"]["verdict"] == "pass" and done["detail"]["records"]["kept"] == 87
    assert len(done["used"]) == 3  # reference slices, probe panel, QC reference cohort, each with its pinned hash


def test_an_abstained_run_writes_stage_abstained(tmp_path):
    run, log, path = events_of(tmp_path, "synthetic_conflict_rewritten_header.vcf")
    assert [e["kind"] for e in log.events()] == ["stage_started", "stage_abstained", "report_emitted"]
    assert log.events()[1]["detail"]["abstention_codes"] == ["BUILD_CONFLICT"]
    assert verify_chain(path).ok is True


def test_events_hold_no_name_genotype_coordinate_or_file_hash(tmp_path):
    run, log, path = events_of(tmp_path, "synthetic_trio_grch38.vcf", declared=Declared(assay="WES", pedigree=TRIO))
    text = path.read_text(encoding="utf-8")
    for needle in ("SYN_PROBAND", "SYN_FATHER", "SYN_MOTHER", "0/1", "1-100-G-A", "chr1\t"):
        assert needle not in text
    emitted = log.events()[-1]
    assert emitted["output_hash"] and json.loads(run.report_json)  # the output hash is the SHA-256 of the canonical report, not of the VCF


def test_a_report_that_fails_the_screen_writes_no_report_emitted(tmp_path):
    log = ProvenanceLog(tmp_path / "events.jsonl")
    bad = {"egress_ceiling": "E0"}
    with pytest.raises(EgressViolation):
        run_s02(
            example_text("synthetic_single_grch38.vcf"),
            at=AT,
            run_id="run_pv1",
            declared=Declared(assay="WES"),
            bundle=bundle(),
            log=log,
            governance_record=bad,
        )
    assert "report_emitted" not in [e["kind"] for e in log.events()]


def test_two_runs_append_to_one_chain(tmp_path):
    log = ProvenanceLog(tmp_path / "events.jsonl")
    run_example("synthetic_single_grch38.vcf", log=log)
    run_example("synthetic_conflict_rewritten_header.vcf", log=log)
    assert log.count == 6 and verify_chain(tmp_path / "events.jsonl").ok is True
