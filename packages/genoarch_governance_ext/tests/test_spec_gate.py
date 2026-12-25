"""A test that reads the specification folder skips, with one sentence that names what it expects (VER26-002).

It skips when GENOARCH_SPEC_DIR is unset or names a folder that lacks the examples.
"""

from __future__ import annotations

import os
import subprocess
import sys

from tests._helpers import PACKAGE


def test_an_unset_or_wrong_folder_gives_one_sentence_that_names_the_folders_and_not_the_path(tmp_path):
    from tests._helpers import spec_gate

    assert spec_gate(None, "SF1_examples") == "GENOARCH_SPEC_DIR is not set" and spec_gate("", "SF1_examples") == "GENOARCH_SPEC_DIR is not set"
    reason = spec_gate(str(tmp_path), "SF1_examples", "SF2_examples")
    assert reason is not None and "SF1_examples" in reason and "SF2_examples" in reason and str(tmp_path) not in reason and ". " not in reason
    (tmp_path / "SF1_examples").mkdir()
    assert spec_gate(str(tmp_path), "SF1_examples", "SF2_examples") is not None
    (tmp_path / "SF2_examples").mkdir()
    assert spec_gate(str(tmp_path), "SF1_examples", "SF2_examples") is None


def test_the_spec_compare_tests_skip_and_do_not_error_on_a_folder_without_the_examples(tmp_path):
    env = dict(os.environ, GENOARCH_SPEC_DIR=str(tmp_path))
    command = [sys.executable, "-m", "pytest", "-q", "-rs", "-p", "no:cacheprovider", "tests/test_spec_compare.py"]
    result = subprocess.run(command, capture_output=True, text=True, timeout=120, cwd=PACKAGE, env=env, check=False)
    out = result.stdout + result.stderr
    assert result.returncode == 0 and "2 skipped" in out and "SF1_examples" in out and "failed" not in out and "error" not in out.lower()
    assert str(tmp_path) not in out
