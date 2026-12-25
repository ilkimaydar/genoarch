"""The worked example: synthetic input, byte-stable golden output, the command line, and the README snippets run as written."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
from genoarch_handoff_chain.example import SYNTHETIC_NOTICE, render, run_example
from handoff_chain_helpers import ADDRESS_SHAPED

PACKAGE_DIR = Path(__file__).resolve().parent.parent
INPUT = PACKAGE_DIR / "examples" / "chain_input.synthetic.json"
GOLDEN = PACKAGE_DIR / "examples" / "chain_output.golden.json"


def data():
    return json.loads(INPUT.read_text(encoding="utf-8"))


def test_the_example_input_and_output_carry_the_synthetic_notice():
    assert data()["synthetic_notice"] == SYNTHETIC_NOTICE == "SYNTHETIC, not a real person"
    assert json.loads(GOLDEN.read_text(encoding="utf-8"))["synthetic_notice"] == SYNTHETIC_NOTICE


def test_the_example_output_equals_the_golden_file_byte_for_byte():
    assert render(run_example(data())).encode("utf-8") == GOLDEN.read_bytes()


def test_the_command_line_prints_the_golden_bytes_under_another_hash_seed():
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(sys.path), "PYTHONHASHSEED": "4242"}
    done = subprocess.run([sys.executable, "-m", "genoarch_handoff_chain", str(INPUT)], capture_output=True, env=env, timeout=80)
    assert done.returncode == 0 and done.stdout == GOLDEN.read_bytes()


def test_the_command_line_refuses_a_bad_call_with_a_code_only(tmp_path):
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)}
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({**data(), "case_label": ADDRESS_SHAPED}), encoding="utf-8")
    done = subprocess.run([sys.executable, "-m", "genoarch_handoff_chain", str(bad)], capture_output=True, env=env, timeout=80, text=True)
    assert done.returncode == 2 and "CASE_LABEL_INVALID" in done.stderr and ADDRESS_SHAPED not in done.stderr + done.stdout
    usage = subprocess.run([sys.executable, "-m", "genoarch_handoff_chain"], capture_output=True, env=env, timeout=80, text=True)
    assert usage.returncode == 2


def test_an_input_without_the_notice_is_refused():
    with pytest.raises(ValueError):
        run_example({k: v for k, v in data().items() if k != "synthetic_notice"})


def test_the_golden_output_holds_the_decisions_it_is_meant_to_show():
    out = json.loads(GOLDEN.read_text(encoding="utf-8"))
    assert out["s04"]["criteria"]["2-200000200-G-A"] == ["BS1"] and out["s04"]["flags"]["2-200000200-G-A"]["bs1_candidate"] is True
    assert out["s05_id_gate"]["held"] and out["s05"]["held_variants"] == [["7-100000100-C-T", "P_BAYES_MISSING"]]
    assert "points" not in out["s16_evidence"]["item"] and out["s16_evidence"]["item"]["strength"] == "moderate"


def test_every_python_block_of_the_readme_runs_as_written():
    text = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")
    blocks = re.findall(r"```python\n(.*?)```", text, flags=re.S)
    assert blocks, "the README has no python block"
    cwd = os.getcwd()
    os.chdir(PACKAGE_DIR)
    try:
        for block in blocks:
            exec(compile(block, "README", "exec"), {"__name__": "readme_example"})  # noqa: S102 - the README is part of this package
    finally:
        os.chdir(cwd)
