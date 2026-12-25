"""The README's code block runs and prints what the README says it prints."""
from __future__ import annotations

import contextlib
import io
import os
import re
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent.parent


def test_the_readme_example_block_runs_and_prints_the_documented_output():
    text = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")
    code = re.search(r"```python\n(.*?)```", text, re.S).group(1)
    expected = re.search(r"Printed:\n\n```text\n(.*?)```", text, re.S).group(1)
    buffer = io.StringIO()
    previous = os.getcwd()
    os.chdir(PACKAGE_DIR)
    try:
        with contextlib.redirect_stdout(buffer):
            exec(compile(code, "README.md", "exec"), {"__name__": "__readme__"})
    finally:
        os.chdir(previous)
    assert buffer.getvalue() == expected


def test_every_backlog_task_is_listed_once_with_one_status_word():
    text = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")
    rows = re.findall(r"^\| (S18-\d\d) [^|]*\| (BUILT|PARTIAL|NOT BUILT)", text, re.M)
    assert [task for task, _ in rows] == [f"S18-{number:02d}" for number in range(1, 15)]


def test_the_readme_names_the_shims_the_conflicts_and_the_unverified_items():
    text = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")
    for needle in ("integration shim", "Integration shims", "S09", "UNVERIFIED", "Research use only", "SYNTHETIC", "stand-in"):
        assert needle in text or needle.lower() in text.lower(), needle
