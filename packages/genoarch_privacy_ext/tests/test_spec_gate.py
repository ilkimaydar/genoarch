"""The test that compares the message templates with the specification skips when the folder lacks the file (VER26-002).

The skip is one sentence that names the file it expects.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1]

TEST = "tests/test_gate.py::test_the_message_templates_are_the_ones_in_the_specification_when_the_plan_folder_is_given"


def test_a_folder_without_the_sf3_file_gives_a_skip_that_names_the_file_and_not_an_error(tmp_path):
    env = dict(os.environ, GENOARCH_SPEC_DIR=str(tmp_path))
    command = [sys.executable, "-m", "pytest", "-q", "-rs", "-p", "no:cacheprovider", TEST]
    done = subprocess.run(command, capture_output=True, text=True, timeout=120, cwd=PACKAGE, env=env, check=False)
    out = done.stdout + done.stderr
    assert done.returncode == 0 and "1 skipped" in out and "SF3 - De-identification and privacy risk.md" in out and "failed" not in out
    assert str(tmp_path) not in out
