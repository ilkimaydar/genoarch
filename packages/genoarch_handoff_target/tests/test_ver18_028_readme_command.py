"""VER18-028: the shell command of the README runs as written and prints chain_report.golden.json byte for byte.

The README used to give the command without the path setup, and run as written it ended in a ModuleNotFoundError for a sibling package. The test reads the
command from the README (so the sentence and the test cannot drift apart), runs it in the package folder with no PYTHONPATH of its own, and compares the
output with the committed golden file. The command is written for a POSIX shell; the test is skipped where there is no bash.
"""

from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[1]
README = (PACKAGE / "README.md").read_text(encoding="utf-8")
PATTERN = re.compile(r'^\s*(PYTHONPATH="[^"\n]*" python -m genoarch_handoff_target \S+)$', re.MULTILINE)


def test_the_readme_holds_one_shell_command_with_the_path_setup():
    assert len(PATTERN.findall(README)) == 1
    assert "../../core" in PATTERN.findall(README)[0] and "../*/" in PATTERN.findall(README)[0]


@pytest.mark.skipif(os.name != "posix" or shutil.which("bash") is None, reason="the README command is written for a POSIX shell")
def test_the_readme_shell_command_runs_as_written_and_prints_the_golden_file():
    command = PATTERN.findall(README)[0].replace(" python ", f" {shlex.quote(sys.executable)} ", 1)
    env = {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}
    done = subprocess.run(["bash", "-c", command], cwd=PACKAGE, env=env, capture_output=True, timeout=120, check=False)
    assert done.returncode == 0, done.stderr[-300:]
    assert done.stdout == (PACKAGE / "examples" / "chain_report.golden.json").read_bytes()
