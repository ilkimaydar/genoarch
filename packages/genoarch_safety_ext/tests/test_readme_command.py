"""VER22-026: the command of the README runs as written, from the package directory, with only the path set-up that the README states.

The older README test checks that the command text is present and that the output matches the golden file; it never ran the command, and the README did not say
how to put the sibling packages on the path. This test takes the command line out of the README, runs it in a child process with an environment that holds
nothing but the assignments written on that line, and compares the whole output with the golden file.
"""

import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent.parent
README = PACKAGE_DIR / "README.md"
GOLDEN = PACKAGE_DIR / "examples" / "golden" / "ext_default.golden.txt"
SIBLINGS = ("genoarch_schema", "genoarch_connectors", "genoarch_resources", "genoarch_prov", "genoarch_safety")


def readme_command() -> list:
    """The first command line of a fenced block of the Worked example section that runs the module, split into words."""
    section = README.read_text(encoding="utf-8").split("## Worked example")[1].split("\n## ")[0]
    for block in re.findall(r"```\n(.*?)```", section, flags=re.S):
        line = block.strip()
        if "-m genoarch_safety_ext" in line:
            return shlex.split(line)
    raise AssertionError("the Worked example section has no command that runs the module")


def test_the_readme_command_states_the_path_set_up_for_every_sibling_package():
    words = readme_command()
    assignments = [w for w in words if re.match(r"^[A-Z_]+=", w)]
    assert [a.split("=")[0] for a in assignments] == ["PYTHONPATH"], assignments
    entries = assignments[0].split("=", 1)[1].split(os.pathsep)
    assert entries[0] == "." and sorted(entries[1:]) == sorted(f"../{name}" for name in SIBLINGS)
    assert all(not Path(e).is_absolute() for e in entries)  # relative to the package directory, never a workspace path


def test_the_readme_command_runs_as_written_and_prints_the_golden_text():
    words = readme_command()
    env = {"PATH": os.environ.get("PATH", "")}
    while words and re.match(r"^[A-Z_]+=", words[0]):
        name, value = words.pop(0).split("=", 1)
        env[name] = value
    assert words[:3] == ["python", "-m", "genoarch_safety_ext"], words[:3]
    done = subprocess.run([sys.executable] + words[1:], cwd=PACKAGE_DIR, env=env, capture_output=True, text=True, timeout=120, check=False)
    assert done.returncode == 0, done.stderr[-400:]
    assert done.stdout == GOLDEN.read_text(encoding="utf-8")
