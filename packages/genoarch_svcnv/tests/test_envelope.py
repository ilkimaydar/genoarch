"""The platform stage envelope: payload or abstention, hashes, determinism class."""

import copy

from genoarch_schema import DeterminismClass
from genoarch_svcnv import analyse
from genoarch_svcnv.envelope import ENVELOPE_STAGE, to_stage_result
from genoarch_svcnv.example import run_example

from ._helpers import bundle


def test_payload_envelope_carries_the_output_and_both_hashes():
    b = bundle()
    out = run_example(b)
    result = to_stage_result(out, b.raw_input)
    assert result.stage == ENVELOPE_STAGE == "sv_cnv_analysis" and result.determinism_class is DeterminismClass.EXACT
    assert result.payload["events"] == out["events"] and result.payload["stage"] == out["stage"] and result.abstention is None
    assert result.input_hash and result.output_hash and result.verify_output_hash()


def test_input_hash_follows_the_input_and_the_output_hash_follows_the_payload():
    b = bundle()
    out = run_example(b)
    first = to_stage_result(out, b.raw_input)
    again = to_stage_result(out, copy.deepcopy(b.raw_input))
    other = to_stage_result(out, {**b.raw_input, "as_of": "2026-12-02"})
    assert first.input_hash == again.input_hash and first.output_hash == again.output_hash and first.input_hash != other.input_hash
    changed = to_stage_result({**out, "verdict": "complete"}, b.raw_input)
    assert changed.output_hash != first.output_hash


def test_whole_run_abstention_becomes_an_abstention_envelope():
    from dataclasses import replace

    b = bundle()
    refused = analyse(replace(b.inp, as_of="2026-11-30"), b.files, genes=b.genes, dosage=b.dosage)
    result = to_stage_result(refused, b.raw_input)
    assert result.payload is None and result.abstention.code == "ASOF_UNSATISFIABLE" and result.verify_output_hash()
