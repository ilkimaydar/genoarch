"""The one test that reads the specification folder skips when GENOARCH_SPEC_DIR names a folder without it (VER26-002).

The skip is one sentence that names the folder it expects.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1]
TEST = "tests/test_ext_example.py::test_the_spec_copy_has_not_drifted_from_the_original"


def run(spec_dir: str) -> str:
    env = dict(os.environ, GENOARCH_SPEC_DIR=spec_dir)
    command = [sys.executable, "-m", "pytest", "-q", "-rs", "-p", "no:cacheprovider", TEST]
    done = subprocess.run(command, capture_output=True, text=True, timeout=120, cwd=PACKAGE, env=env, check=False)
    assert done.returncode == 0
    return done.stdout + done.stderr


def test_a_folder_without_the_worked_example_gives_a_skip_that_names_it_and_not_an_error(tmp_path):
    out = run(str(tmp_path))
    assert "1 skipped" in out and "S01_examples" in out and "failed" not in out and "error" not in out.lower() and str(tmp_path) not in out


def test_a_folder_with_an_empty_examples_folder_also_skips(tmp_path):
    (tmp_path / "S01_examples").mkdir()
    out = run(str(tmp_path))
    assert "1 skipped" in out and "S01_examples" in out and "failed" not in out
