"""VER22-008: the command in the README runs as written from the package folder, with its own path setup and nothing inherited from the test run."""

from __future__ import annotations

import os
import re
import shlex
import subprocess
import sys
from pathlib import Path
from typing import List

PACKAGE = Path(__file__).resolve().parents[1]
GOLDEN = PACKAGE / "examples" / "walkthrough_ext.golden.txt"


def readme_command() -> List[str]:
    """The words of the first fenced command after the sentence that says to run the example from this directory."""
    section = (PACKAGE / "README.md").read_text(encoding="utf-8").split("Run it from this directory:", 1)[1]
    block = re.search(r"```\w*\n(.*?)```", section, re.S)
    assert block is not None, "the README has no fenced command after the run sentence"
    return shlex.split(block.group(1).replace("\\\n", " "))


def test_the_readme_command_names_its_own_python_path_and_every_folder_exists():
    tokens = readme_command()
    assert "python" in tokens and tokens[0].startswith("PYTHONPATH="), "the README command has no PYTHONPATH assignment"
    entries = tokens[0].split("=", 1)[1].split(":")
    assert entries[0] == "." and "../genoarch_routing" in entries
    assert all((PACKAGE / entry).is_dir() for entry in entries)


def test_the_readme_command_runs_as_written_and_prints_the_golden_text():
    tokens = readme_command()
    split = tokens.index("python")
    env = {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}
    for assignment in tokens[:split]:
        key, value = assignment.split("=", 1)
        env[key] = value
    done = subprocess.run([sys.executable, *tokens[split + 1 :]], cwd=PACKAGE, env=env, capture_output=True, timeout=80, check=False)
    assert done.returncode == 0, done.stderr[-400:]
    assert done.stdout == GOLDEN.read_bytes()
