"""The command line reads local files only, prints the golden output and exits with the harness status."""

import json
import os
import subprocess
import sys

from genoarch_svcnv.cli import main

from ._helpers import EXAMPLES


def test_run_prints_the_golden_output(capsys):
    assert main(["run", str(EXAMPLES / "case.synthetic.json")]) == 0
    assert capsys.readouterr().out == (EXAMPLES / "golden_worked_example.json").read_text(encoding="utf-8")


def test_selftest_prints_the_recorded_lines_and_exits_zero(capsys):
    assert main(["selftest", str(EXAMPLES / "case.synthetic.json"), "--oracle", str(EXAMPLES / "s20_reference.py.txt")]) == 0
    out = capsys.readouterr().out
    assert out == (EXAMPLES / "selftest.out.txt").read_text(encoding="utf-8") and out.splitlines()[-1].startswith("SUMMARY pass=")


def test_selftest_without_an_oracle_does_not_pass_a1b(capsys):
    assert main(["selftest", str(EXAMPLES / "case.synthetic.json")]) == 0
    assert any(line.startswith("NOT_RUN A1b") for line in capsys.readouterr().out.splitlines())


def test_module_entry_point_runs_in_a_fresh_interpreter():
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(p for p in sys.path if p)}
    done = subprocess.run(
        [sys.executable, "-m", "genoarch_svcnv", "run", str(EXAMPLES / "case.synthetic.json")], capture_output=True, text=True, env=env, check=False, timeout=60
    )
    assert done.returncode == 0 and json.loads(done.stdout)["verdict"] == "partial"


def test_a_missing_oracle_or_case_file_is_an_error_not_a_pass(tmp_path):
    import pytest

    with pytest.raises((SystemExit, FileNotFoundError, OSError)):
        main(["selftest", str(EXAMPLES / "case.synthetic.json"), "--oracle", str(tmp_path / "missing.py")])
    with pytest.raises((SystemExit, FileNotFoundError, OSError)):
        main(["run", str(tmp_path / "missing.json")])
