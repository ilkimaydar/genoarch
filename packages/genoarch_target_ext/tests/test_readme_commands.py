"""The commands of the README's worked example run as written, from the package folder, and print what the golden file holds (VER22-014)."""

import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent.parent
README = PACKAGE_DIR / "README.md"
GOLDEN = PACKAGE_DIR / "examples" / "golden_output.json"


def worked_example_commands() -> list[str]:
    """The shell lines of the first fenced block under "Worked example", with line continuations joined."""
    text = README.read_text(encoding="utf-8")
    block = re.search(r"```\n(.*?)```", text[text.index("## Worked example") :], flags=re.DOTALL)
    assert block is not None
    return [line.strip() for line in block.group(1).replace("\\\n", " ").splitlines() if line.strip()]


def run_as_written(command: str) -> subprocess.CompletedProcess:
    """Run one README line in the package folder. Leading NAME=value words become environment variables; `python` is the interpreter of this run.
    A PYTHONPATH of the caller is dropped, so only what the README line itself states can make the imports work."""
    words = shlex.split(command)
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    while words and re.fullmatch(r"[A-Z_]+=.*", words[0]):
        name, _, value = words.pop(0).partition("=")
        env[name] = value
    assert words[0] == "python", command
    return subprocess.run([sys.executable, *words[1:]], cwd=PACKAGE_DIR, env=env, capture_output=True, text=True, timeout=120, check=False)


def test_the_readme_worked_example_has_the_two_commands_and_says_where_to_run_them():
    commands = worked_example_commands()
    assert len(commands) == 2 and commands[1] == "python examples/build_examples.py --check"
    assert commands[0].endswith("python -m genoarch_target_ext run examples/worked_example.synthetic.json")
    text = README.read_text(encoding="utf-8")
    assert "from this package folder" in text and "PYTHONPATH" in commands[0]


def test_the_run_command_of_the_readme_works_as_written_and_prints_the_golden_output():
    done = run_as_written(worked_example_commands()[0])
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout == GOLDEN.read_text(encoding="utf-8")


def test_the_check_command_of_the_readme_works_as_written():
    done = run_as_written(worked_example_commands()[1])
    assert (done.returncode, done.stdout.strip()) == (0, "golden output matches")
