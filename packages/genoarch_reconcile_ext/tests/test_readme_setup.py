"""VER21-016: the README's setup line makes the stated commands run from the package folder with nothing installed, and the output is the golden text."""

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
from _ext_util import PACKAGE

README = (PACKAGE / "README.md").read_text(encoding="utf-8")
SETUP = re.search(r"^export PYTHONPATH=(\S+)$", README, re.M)


def entries() -> list[str]:
    assert SETUP, "the README has no `export PYTHONPATH=...` setup line"
    return SETUP.group(1).split(":")


def test_the_setup_line_starts_with_the_package_and_names_every_sibling_it_imports_and_each_folder_exists():
    listed = entries()
    assert listed[0] == "."
    sources = "\n".join(p.read_text(encoding="utf-8") for p in (PACKAGE / "genoarch_reconcile_ext").glob("*.py"))
    imported = set(re.findall(r"^\s*(?:from|import) (genoarch_[a-z0-9_]+)", sources, re.M)) - {"genoarch_reconcile_ext"}
    assert imported <= {Path(e).name for e in listed[1:]}, sorted(imported - {Path(e).name for e in listed[1:]})
    assert all((PACKAGE / entry).resolve().is_dir() for entry in listed)


@pytest.mark.parametrize("command", ["walkthrough", "check-examples"])
def test_the_stated_command_runs_from_the_package_folder_with_the_setup_line(command):
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(entries())}
    done = subprocess.run([sys.executable, "-m", "genoarch_reconcile_ext", command], cwd=PACKAGE, env=env, capture_output=True, text=True, timeout=180)
    assert done.returncode == 0, done.stderr[-300:]
    if command == "walkthrough":
        assert done.stdout == (PACKAGE / "examples" / "golden" / "walkthrough.txt").read_text(encoding="utf-8")
    else:
        assert "SUMMARY" in done.stdout and "FAIL" not in done.stdout
