"""Stage events through genoarch_prov (composition by import) and the evaluation harness."""

from __future__ import annotations

import pytest
from genoarch_curation import (
    PLACEHOLDER_TABLES,
    STAGES,
    SYNTHETIC_TABLES,
    bridge,
    combine_genes,
    is_abstained,
    record_stage,
    score_variants,
    wilson_interval,
)
from genoarch_prov import GENESIS_HASH, ChainCorruptError, ProvenanceLog, read_events, verify_chain
from genoarch_schema import sha256_hex

from .helpers import VARIANT, bridge_input, load, records_of, rows_of, scenario, variant_of

AT = "2026-12-11T00:00:00Z"


def _outputs():
    case = load("sb4_4b_cases.json")["cases"][0]
    genes = load("sb4_4e_cases.json")["genes"]
    return {
        "4b": score_variants([variant_of(case)], rows_of(case), licence_mode=case["mode"]),
        "4e": combine_genes({g["symbol"]: records_of(g) for g in genes}, SYNTHETIC_TABLES),
        "4f": bridge(bridge_input(load("sb4_4f_cases.json")["cases"][0]), PLACEHOLDER_TABLES),
        "4g": scenario().output(AT),
    }


def test_every_row_writes_two_events_to_a_log_that_verifies(tmp_path):
    log = ProvenanceLog(tmp_path / "prov.jsonl")
    outs = _outputs()
    for row, out in outs.items():
        events = record_stage(log, row, out, run_id="run-syn-1", at=AT)
        assert [e["kind"] for e in events] == ["stage_started", "stage_succeeded"] and events[0]["stage"] == events[1]["stage"] == STAGES[row]
        assert events[1]["output_hash"] == sha256_hex(out) and events[1]["detail"]["row"] == row
    report = verify_chain(tmp_path / "prov.jsonl")
    assert report.ok and report.count == 8
    assert ProvenanceLog(tmp_path / "prov.jsonl").head_hash == log.head_hash != GENESIS_HASH
    assert len(read_events(tmp_path / "prov.jsonl")) == 8


def test_a_changed_output_changes_the_recorded_hash_and_a_changed_log_byte_is_detected(tmp_path):
    outs = _outputs()
    a = record_stage(ProvenanceLog(tmp_path / "a.jsonl"), "4f", outs["4f"], run_id="r1", at=AT)[1]["output_hash"]
    changed = dict(outs["4f"], needs=[{"code": "X"}])
    b = record_stage(ProvenanceLog(tmp_path / "b.jsonl"), "4f", changed, run_id="r1", at=AT)[1]["output_hash"]
    assert a != b
    text = (tmp_path / "a.jsonl").read_text(encoding="utf-8")
    (tmp_path / "a.jsonl").write_text(text.replace("stage_started", "stage_skipped", 1), encoding="utf-8")
    with pytest.raises(ChainCorruptError):
        ProvenanceLog(tmp_path / "a.jsonl")


def test_a_row_that_produced_no_usable_result_is_recorded_as_abstained(tmp_path):
    case = load("sb4_4b_cases.json")["cases"][3]
    out = score_variants([variant_of(case)], rows_of(case), licence_mode="open_only")
    assert is_abstained("4b", out)
    events = record_stage(ProvenanceLog(tmp_path / "p.jsonl"), "4b", out, run_id="r1", at=AT)
    assert events[1]["kind"] == "stage_abstained" and events[1]["detail"]["abstained"] == 1
    blocked = bridge(bridge_input(load("sb4_4f_cases.json")["cases"][2]), PLACEHOLDER_TABLES)
    assert is_abstained("4f", blocked) and not is_abstained("4f", _outputs()["4f"]) and not is_abstained("4g", _outputs()["4g"])
    nothing = combine_genes({}, SYNTHETIC_TABLES)
    assert not is_abstained("4e", nothing) and not is_abstained("4b", {"variants": []})


def test_an_unknown_row_is_a_key_error(tmp_path):
    with pytest.raises(KeyError):
        record_stage(ProvenanceLog(tmp_path / "p.jsonl"), "4x", {}, run_id="r1", at=AT)


def test_wilson_interval_reference_values_and_edges():
    lo, hi = wilson_interval(0, 10)
    assert lo == 0.0 and 0.25 < hi < 0.35
    lo, hi = wilson_interval(10, 10)
    assert hi == 1.0 and 0.65 < lo < 0.75
    lo, hi = wilson_interval(50, 100)
    assert abs(lo - 0.4038) < 1e-3 and abs(hi - 0.5962) < 1e-3
    assert wilson_interval(0, 0) is None and wilson_interval(5, 4) is None and wilson_interval(-1, 4) is None


def test_the_variant_key_in_every_fixture_is_the_reference_key():
    assert variant_of(load("sb4_4b_cases.json")["cases"][0]).id == VARIANT
