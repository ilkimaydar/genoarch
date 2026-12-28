"""The worked example (examples/ input, README walk-through, golden output) runs offline and gives the stored bytes."""
from __future__ import annotations

import json

import pytest
from genoarch_replay.worked_example import DEFAULT_INPUT, HEADER, load_input, render_summary, run_example

from ._helpers import GOLDEN

GOLDEN_FILE = GOLDEN / "worked_example.golden.json"


def test_the_example_output_equals_the_golden_file_byte_for_byte():
    assert render_summary(run_example()) == GOLDEN_FILE.read_text(encoding="utf-8")


def test_main_prints_the_golden_bytes_for_the_default_input_and_for_a_path_argument(capsys):
    from genoarch_replay.worked_example import main
    expected = GOLDEN_FILE.read_text(encoding="utf-8")
    assert main([]) == 0 and capsys.readouterr().out == expected
    assert main([str(DEFAULT_INPUT)]) == 0 and capsys.readouterr().out == expected


def test_the_input_file_and_the_golden_say_they_are_synthetic():
    data = json.loads(DEFAULT_INPUT.read_text(encoding="utf-8"))
    assert data["header"] == HEADER == "SYNTHETIC, not a real person" and next(iter(data)) == "header"
    assert json.loads(GOLDEN_FILE.read_text(encoding="utf-8"))["header"] == HEADER


def test_an_input_without_the_synthetic_header_is_refused(tmp_path):
    data = json.loads(DEFAULT_INPUT.read_text(encoding="utf-8"))
    for bad in ({**data, "header": "a real case"}, {k: v for k, v in data.items() if k != "header"}):
        path = tmp_path / "input.json"
        path.write_text(json.dumps(bad), encoding="utf-8")
        with pytest.raises(ValueError, match="synthetic"):
            load_input(path)


def test_the_golden_numbers_are_the_worked_example_of_the_spec():
    golden = json.loads(GOLDEN_FILE.read_text(encoding="utf-8"))
    cohort = golden["f6b_cohort"]
    assert cohort["admission"]["need"] == 2950 and cohort["at_kill"]["counts"]["complete"] == 19 and cohort["at_kill"]["counts"]["queued"] == 30
    assert cohort["final"]["settled"] == 2923 and cohort["final"]["held"] == 0 and all(cohort["invariants"].values())
    assert cohort["refused_400"]["message"].startswith("This cohort will not start: about 24,000 credits needed, 20,000 available.")
    assert golden["f2a_usage"]["total"] == 2923 and golden["f2a_usage"]["ledger_mismatch"] == []
    run = golden["f6c_run"]
    assert run["verify_issued"]["verdict"] == "consistent_issued" and run["verify_forged"]["verdict"] == "consistent_not_issued"
    assert run["verify_tampered"]["flagged_stages"] == ["toy_float_sum"] and run["replay"]["service_calls"] == 0
    assert run["diff"]["counts"] == {"added": 2, "changed": 1, "removed": 1, "unchanged": 8}
