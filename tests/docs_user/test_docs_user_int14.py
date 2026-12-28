"""INT14 (2026-12-25): the test count that a package README states equals what pytest collects for that package on this tree.

Three package READMEs state how many tests their package runs (genoarch_landscape, genoarch_landscape_ext, genoarch_omics). A merged branch that adds or
removes a test makes the sentence false, and nothing noticed: at INT13's tip the landscape_ext README said 259 while the suite ran 260 (FIX07 added one
test). Each of the three packages has no skipped test, so the count that pytest collects equals the count that passes. The packages are collected in a
child process with the package folder as the only argument, as the READMEs tell a reader to run them.
"""

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

CLAIMS = (
    ("genoarch_landscape", r"runs (\d+) tests on Python 3\.12 and 3\.13"),
    ("genoarch_landscape_ext", r"runs (\d+) tests on Python 3\.12 and 3\.13"),
    ("genoarch_omics", r"(\d+) tests pass on Python 3\.12 and on 3\.13"),
)


def _collected(name: str) -> int:
    # FIX10A (VER32A-003): a PYTEST_ADDOPTS of -q in the caller's environment makes the child quieter by one more step, and then it prints
    # per-file counts and no total line; the child runs without the variable so that the summary line is the one that this reader looks for.
    env = {key: value for key, value in os.environ.items() if key != "PYTEST_ADDOPTS"}
    run = subprocess.run(
        [sys.executable, "-B", "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", f"packages/{name}"],
        cwd=ROOT, env=env, capture_output=True, text=True, timeout=300, check=False,
    )
    found = re.search(r"(\d+) tests? collected", run.stdout)
    assert found, run.stdout[-400:] + run.stderr[-400:]
    return int(found.group(1))


@pytest.mark.parametrize("name,pattern", CLAIMS)
def test_the_test_count_a_readme_states_equals_the_number_pytest_collects(name, pattern):
    pytest.importorskip("hypothesis")
    text = " ".join((ROOT / "packages" / name / "README.md").read_text(encoding="utf-8").split())
    stated = re.findall(pattern, text)
    assert len(stated) == 1, (name, stated)
    collected = _collected(name)
    assert int(stated[0]) == collected, f"{name}: the README states {stated[0]} tests and pytest collects {collected}"
