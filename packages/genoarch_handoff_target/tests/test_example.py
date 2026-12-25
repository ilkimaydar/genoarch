"""The worked example: the input carries the synthetic notice, the report is the golden file byte for byte, and a rerun gives the same bytes."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
from genoarch_handoff_target import HandoffRefused
from genoarch_handoff_target.cli import build_report, main

from .helpers import NOTICE

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
INPUT = EXAMPLES / "chain_input.synthetic.json"
GOLDEN = EXAMPLES / "chain_report.golden.json"


def render(document) -> str:
    return json.dumps(build_report(document), indent=1, sort_keys=True, ensure_ascii=True) + "\n"


def test_the_input_names_itself_synthetic():
    document = json.loads(INPUT.read_text(encoding="utf-8"))
    assert document["synthetic_notice"] == NOTICE
    assert json.loads(GOLDEN.read_text(encoding="utf-8"))["synthetic_notice"] == NOTICE


def test_the_report_equals_the_golden_file_byte_for_byte():
    assert render(json.loads(INPUT.read_text(encoding="utf-8"))) == GOLDEN.read_text(encoding="utf-8")


def test_a_rerun_in_a_fresh_interpreter_gives_the_same_bytes():
    paths = [entry for entry in sys.path if entry]
    code = "import json, sys\nsys.path[:0] = json.loads(sys.argv[1])\nfrom genoarch_handoff_target.cli import main\nsys.exit(main([sys.argv[2]]))\n"
    done = subprocess.run([sys.executable, "-I", "-c", code, json.dumps(paths), str(INPUT)], capture_output=True, text=True, timeout=60, check=True)
    assert done.stdout == GOLDEN.read_text(encoding="utf-8")


def test_the_two_targets_show_the_gate_the_stubs_and_the_stamp():
    report = json.loads(GOLDEN.read_text(encoding="utf-8"))
    proceeds, abstains = report["targets"]
    assert proceeds["s11"] == "runs" and abstains["s11"]["skipped_with"] == "HO_UPSTREAM_ABSTAINED"
    assert proceeds["s18"]["run_digest"] != proceeds["s18"]["source_digest"]
    assert {stage: item["code"] for stage, item in report["stubs"].items()} == {"S12": "NOT_BUILT", "S13": "NOT_BUILT"}


def test_negative_an_input_without_the_notice_is_refused_and_a_bad_call_returns_two(tmp_path, capsys):
    document = json.loads(INPUT.read_text(encoding="utf-8"))
    del document["synthetic_notice"]
    with pytest.raises(HandoffRefused):
        build_report(document)
    path = tmp_path / "no_notice.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    assert main([str(path)]) == 1
    assert main([]) == 2
    assert "usage" in capsys.readouterr().err
