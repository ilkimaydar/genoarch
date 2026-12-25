"""VER11-028: `selftest --oracle <file>` executes the named file as Python, so the help text says so and only a file inside the package examples folder is
accepted unless the caller adds `--trust-oracle`. The files written here only create an empty marker file in a temporary folder."""

from __future__ import annotations

import os

import pytest
from genoarch_svcnv.cli import load_oracle, main

from ._helpers import EXAMPLES, ORACLE_COPY

CASE = str(EXAMPLES / "case.synthetic.json")


def _oracle_file(tmp_path):
    marker = tmp_path / "marker.txt"
    path = tmp_path / "oracle_probe.py"
    path.write_text(f"from pathlib import Path\nPath({str(marker)!r}).write_text('ran', encoding='utf-8')\n", encoding="utf-8")
    return path, marker


def test_a_file_outside_the_examples_folder_is_refused_before_it_runs(tmp_path):
    path, marker = _oracle_file(tmp_path)
    with pytest.raises(SystemExit) as caught:
        main(["selftest", CASE, "--oracle", str(path)])
    assert "oracle" in str(caught.value) and "--trust-oracle" in str(caught.value) and not marker.exists()
    with pytest.raises(SystemExit):
        load_oracle(str(path))
    assert not marker.exists()


def test_the_trust_flag_lets_another_file_run(tmp_path):
    path, marker = _oracle_file(tmp_path)
    assert load_oracle(str(path), trust_outside_examples=True) is not None and marker.read_text(encoding="utf-8") == "ran"


def test_the_shipped_copy_needs_no_flag():
    assert load_oracle(str(EXAMPLES / ORACLE_COPY)) is not None


def test_a_dot_dot_path_cannot_reach_a_file_outside_the_examples_folder(tmp_path):
    path, marker = _oracle_file(tmp_path)
    sneaky = os.path.join(str(EXAMPLES), os.path.relpath(path, EXAMPLES))  # starts with the examples folder as text, resolves to the file elsewhere
    assert sneaky.startswith(str(EXAMPLES)) and os.path.samefile(sneaky, path)
    with pytest.raises(SystemExit):
        load_oracle(str(sneaky))
    assert not marker.exists()


def test_the_help_text_says_that_the_file_is_executed(capsys):
    with pytest.raises(SystemExit) as caught:
        main(["selftest", "--help"])
    assert caught.value.code == 0
    text = " ".join(capsys.readouterr().out.split())
    assert "executed" in text and "--trust-oracle" in text
