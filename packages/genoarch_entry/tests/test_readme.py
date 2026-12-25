"""The README: its worked example runs and prints what it says, and the sections the brief requires are there and say what the code does."""

from __future__ import annotations

import contextlib
import io
import os
import re
import subprocess
import sys
from pathlib import Path

import genoarch_entry as ge

PACKAGE_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = PACKAGE_DIR.parent.parent
README = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")


def block(language: str, index: int = 0) -> str:
    return re.findall(r"```%s\n(.*?)```" % language, README, re.DOTALL)[index]


def section(title: str) -> str:
    match = re.search(r"^## %s\n(.*?)(?=^## |\Z)" % re.escape(title), README, re.DOTALL | re.MULTILINE)
    assert match is not None, title
    return match.group(1)


def test_the_worked_example_runs_and_prints_exactly_the_expected_output(monkeypatch):
    monkeypatch.chdir(PACKAGE_DIR)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        exec(compile(block("python"), "README.md", "exec"), {"__name__": "readme_example"})
    assert out.getvalue() == block("text", 0)


def test_the_worked_example_only_uses_names_the_package_exports():
    code = block("python")
    imported = re.search(r"from genoarch_entry import (.+)", code)
    assert imported is not None
    for name in (n.strip() for n in imported.group(1).split(",")):
        assert name in ge.__all__, name


def test_the_commands_shown_in_the_readme_exist_as_example_files():
    for path in re.findall(r"python -m genoarch_entry (?:question|consent) (examples/[A-Za-z0-9_.]+)", README):
        assert (PACKAGE_DIR / path).exists(), path
    for path in re.findall(r"`(examples/golden/[A-Za-z0-9_.]*)`", README):
        assert (PACKAGE_DIR / path).exists() or path.endswith("/"), path


def test_the_readme_says_what_the_package_does_not_do():
    text = section("What this does not do")
    for phrase in (
        "user interface",
        "attestation service",
        "database table",
        "legal determination",
        "not legal advice",
        "key management",
        "SYNTHETIC replay client",
    ):
        assert phrase in text, phrase
    assert text.count("\n- ") >= 6


def test_the_decision_table_has_one_row_per_owner_decision_this_package_touches():
    text = section("Owner decisions")
    assert [row.split("|")[1].strip() for row in text.splitlines() if row.startswith("| SX1-D")] == ["SX1-D2", "SX1-D3", "SX1-D4", "SX1-D5"]


def test_the_shim_and_conflict_and_unverified_sections_exist_and_are_not_empty():
    shims = section("Integration shims")
    assert shims.count("\n| ") >= 5 and "cgr/1.1" in shims and "ReplayStepClient" in shims
    assert len(re.findall(r"^\d+\. ", section("Spec conflicts"), re.MULTILINE)) == 6
    assert section("UNVERIFIED").count("\n- ") >= 5


def test_the_readme_says_which_sibling_packages_are_composed_and_which_are_not():
    text = section("Composition")
    for name in ("genoarch_schema", "genoarch_gov", "genoarch_prov", "genoarch_connectors", "genoarch_intake"):
        assert name in text


def readme_environment() -> dict:
    """A clean environment holding only what the README's `export PYTHONPATH` line sets; `$PWD` there means the repository root (VER15-08)."""
    match = re.search(r'^export PYTHONPATH="?([^"\n]+)"?$', README, re.MULTILINE)
    assert match is not None, "the README gives no PYTHONPATH line"
    return {"PATH": os.environ.get("PATH", ""), "PYTHONPATH": match.group(1).replace("$PWD", str(REPO_ROOT)), "PYTHONHASHSEED": "0"}


def run_clean(args: list) -> "subprocess.CompletedProcess[str]":
    return subprocess.run([sys.executable] + args, cwd=PACKAGE_DIR, env=readme_environment(), capture_output=True, text=True, timeout=120, check=False)


def test_the_readme_path_line_is_enough_for_the_example_and_every_command_in_a_clean_interpreter():
    done = run_clean(["-c", block("python")])
    assert done.returncode == 0 and done.stderr == "", done.stderr[-300:]
    assert done.stdout == block("text", 0)
    commands = re.findall(r"^python -m genoarch_entry (.+)$", README, re.MULTILINE)
    assert len(commands) == 5
    for command in commands:  # the last one is refused on purpose (a script may not withdraw consent) and exits 1
        done = run_clean(["-m", "genoarch_entry"] + command.split())
        assert "ModuleNotFoundError" not in done.stderr and done.returncode in (0, 1) and done.stdout, command
