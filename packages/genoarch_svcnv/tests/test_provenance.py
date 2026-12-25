"""Provenance events through genoarch_prov: the chain verifies, the kinds are the platform's, and nothing identifying is written."""

import json

from genoarch_prov import ProvenanceLog, verify_chain
from genoarch_svcnv.constants import STAGE_NAMES
from genoarch_svcnv.example import run_example
from genoarch_svcnv.provenance import record_run

from ._helpers import bundle

AT = "2026-12-25T00:00:00Z"


def test_the_run_is_written_as_a_valid_hash_chain(tmp_path):
    out = run_example(bundle())
    log = ProvenanceLog(tmp_path / "prov.jsonl")
    written = record_run(log, out, run_id="run-0001", at=AT)
    assert verify_chain(tmp_path / "prov.jsonl").ok and log.count == len(written)
    kinds = [e["kind"] for e in written]
    assert kinds[0] == "run_started" and kinds[-1] == "run_finished" and kinds.count("stage_started") == 4 and kinds.count("stage_succeeded") == 4
    assert kinds.count("resource_called") == len(out["resources"]) and [e["stage"] for e in written if e["kind"] == "stage_started"] == list(STAGE_NAMES[:4])
    assert written[-1]["detail"] == {"status": "partial"}


def test_an_abstained_run_records_stage_abstained():
    import tempfile
    from pathlib import Path

    from genoarch_svcnv import analyse

    b = bundle()
    refused = analyse(b.inp.__class__(**{**b.inp.__dict__, "as_of": "2026-11-30"}), b.files, genes=b.genes, dosage=b.dosage)
    with tempfile.TemporaryDirectory() as tmp:
        log = ProvenanceLog(Path(tmp) / "p.jsonl")
        written = record_run(log, refused, run_id="run-0002", at=AT)
        assert verify_chain(Path(tmp) / "p.jsonl").ok and [e["kind"] for e in written].count("stage_abstained") == 4
        assert written[-1]["detail"] == {"status": "abstained"}


def test_no_case_label_input_text_or_file_name_is_written(tmp_path):
    b = bundle()
    out = run_example(b)
    log = ProvenanceLog(tmp_path / "prov.jsonl")
    record_run(log, out, run_id="run-0003", at=AT)
    text = (tmp_path / "prov.jsonl").read_text(encoding="utf-8")
    assert b.inp.case_id not in text and "synthetic_sv.vcf" not in text and "GENE_A" not in text and "PROBAND" not in text
    assert not any(k in json.dumps(e) for e in log.events() for k in ("1000000", "VCFv4"))


def test_the_same_output_gives_the_same_chain(tmp_path):
    out = run_example(bundle())
    heads = []
    for name in ("a.jsonl", "b.jsonl"):
        log = ProvenanceLog(tmp_path / name)
        record_run(log, out, run_id="run-0004", at=AT)
        heads.append(log.head_hash)
    assert heads[0] == heads[1]
