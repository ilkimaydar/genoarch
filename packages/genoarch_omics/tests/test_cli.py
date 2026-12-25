"""The command line: the worked example, a run on an input file and the refusal of a bad bundle."""

import json

from genoarch_omics.__main__ import main
from helpers import EXAMPLES, read_json


def test_example_prints_the_golden_summary(capsys):
    assert main(["example"]) == 0
    assert capsys.readouterr().out == (EXAMPLES / "worked_example.golden.txt").read_text(encoding="utf-8")


def test_example_json_is_the_golden_output(capsys):
    assert main(["example", "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == read_json(EXAMPLES / "S07_output.golden.json")


def test_s07_command_runs_an_input_file(capsys):
    argv = ["s07", str(EXAMPLES / "S07_input.synthetic.json"), "--calibration", str(EXAMPLES / "S07_calibration.synthetic.json"), "--synthetic-header"]
    assert main(argv) == 0
    assert json.loads(capsys.readouterr().out) == read_json(EXAMPLES / "S07_output.golden.json")


def test_a_header_without_the_flag_and_a_bad_bundle_are_refused_without_a_trace(capsys, tmp_path):
    assert main(["s07", str(EXAMPLES / "S07_input.synthetic.json")]) == 2
    captured = capsys.readouterr()
    assert captured.out == "" and captured.err.startswith("S07-BUNDLE-INVALID") and "Traceback" not in captured.err
    bad = read_json(EXAMPLES / "S07_input.synthetic.json")
    bad["candidates"][0]["gene_name_of_patient"] = "SYNTHETIC-private-value"
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(bad), encoding="utf-8")
    assert main(["s07", str(path), "--synthetic-header"]) == 2
    err = capsys.readouterr().err
    assert err.startswith("S07-BUNDLE-INVALID") and "SYNTHETIC-private-value" not in err and "gene_name_of_patient" not in err
