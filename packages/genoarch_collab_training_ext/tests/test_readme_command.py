"""The README's worked-example command runs as written, in an environment that holds only what the README names (VER24-IMP81-002).

The older test of the same example gives the child process every entry of sys.path, so it passes where a reader's shell fails. This one reads the command
line out of the README, runs it from the repository root with PYTHONPATH as the only variable, and compares the output with the golden file.
"""

import os
import re
import subprocess
import sys

from ._helpers import EXAMPLES, PACKAGE_DIR

REPO = PACKAGE_DIR.parent.parent
README = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")
COMMAND = re.compile(r"^PYTHONPATH=(\S+) python -m genoarch_collab_training_ext\.example (\S+)$", re.MULTILINE)


def test_the_readme_states_the_path_setup_and_the_example_command_in_one_line():
    found = COMMAND.findall(README)
    assert len(found) == 1
    path, argument = found[0]
    assert "packages/genoarch_collab_training_ext" in path.split(":") and argument == "packages/genoarch_collab_training_ext/examples/session.synthetic.json"
    assert all(entry.startswith("packages/genoarch_") for entry in path.split(":"))


def test_the_readme_command_runs_from_the_repository_root_with_only_its_own_path_and_prints_the_golden_text():
    path, argument = COMMAND.findall(README)[0]
    done = subprocess.run(
        [sys.executable, "-m", "genoarch_collab_training_ext.example", argument],
        cwd=REPO,
        env={"PYTHONPATH": path},  # nothing else is inherited: no sys.path copy, no conftest
        capture_output=True,
        text=True,
        timeout=90,
        check=False,
    )
    assert done.returncode == 0, done.stderr[-300:]
    assert done.stdout == (EXAMPLES / "session.golden.txt").read_text(encoding="utf-8")
    assert os.pathsep not in path or path.count(os.pathsep) >= 3  # a real list of sibling folders, not one entry
