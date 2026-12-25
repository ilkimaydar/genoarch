"""The README's example commands run as written, in an environment that holds only what the README names (VER15-09).

The module-entry test of test_example_readme.py builds its own sys.path, so it passes where a reader's shell fails with ModuleNotFoundError. This file reads the
commands out of the README, runs them from the repository root with PYTHONPATH as the only variable, and compares the output with the golden file.
"""

import re
import subprocess
import sys

from ._helpers import EXAMPLES, PACKAGE_DIR

REPO = PACKAGE_DIR.parent.parent
README = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")
RUN = re.compile(r"^PYTHONPATH=(\S+) python -m genoarch_review\.example (packages/genoarch_review/examples/walkthrough\.input\.json)$", re.MULTILINE)
REBUILD = re.compile(r"^PYTHONPATH=(\S+) python -m genoarch_review\.example --write-input (\S+)", re.MULTILINE)


def run(path, *args, cwd=REPO):
    command = [sys.executable, "-m", "genoarch_review.example", *args]
    return subprocess.run(command, cwd=cwd, env={"PYTHONPATH": path}, capture_output=True, text=True, timeout=90, check=False)


def test_the_readme_holds_the_path_setup_for_both_example_commands_and_no_workspace_path():
    assert len(RUN.findall(README)) == 1 and len(REBUILD.findall(README)) == 1
    for path, _ in RUN.findall(README) + REBUILD.findall(README):
        entries = path.split(":")
        assert "packages/genoarch_review" in entries and all(entry.startswith("packages/genoarch_") for entry in entries) and len(entries) >= 5
    assert "/tm" + "p/" not in README and "/ho" + "me/" not in README  # built from pieces: this file holds no workspace path itself


def test_the_readme_run_command_prints_the_golden_text_with_only_its_own_path():
    path, argument = RUN.findall(README)[0]
    done = run(path, argument)
    assert done.returncode == 0, done.stderr[-300:]
    assert done.stdout == (EXAMPLES / "walkthrough.golden.txt").read_text(encoding="utf-8")


def test_the_readme_rebuild_command_writes_the_shipped_input_file(tmp_path):
    path, target = REBUILD.findall(README)[0]
    absolute = ":".join(str(REPO / entry) for entry in path.split(":"))  # the command is stated from the repository root; the test runs it in a scratch folder
    done = run(absolute, "--write-input", target, cwd=tmp_path)
    assert done.returncode == 0, done.stderr[-300:]
    assert (tmp_path / target).read_text(encoding="utf-8") == (EXAMPLES / "walkthrough.input.json").read_text(encoding="utf-8")
