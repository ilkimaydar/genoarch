"""The README is part of the package: its example runs and prints what it shows, its tables match the code, and it keeps the required sections."""
import contextlib
import io
import re
from pathlib import Path

import genoarch_intake_ext as package
import pytest
from genoarch_intake_ext.policy import DEFAULT_POLICY, AdapterPolicy

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
README = (PACKAGE_ROOT / "README.md").read_text(encoding="utf-8")
SECTIONS = ["## Run it", "## What is in it", "## What this does not do", "## UNVERIFIED and owner decisions", "## Packages"]
POOL_TASKS = [1, 2, 3, 4, 5, 6, 8, 9, 10, 11, 14]


def section(title: str) -> str:
    start = README.index(title)
    rest = README[start + len(title):]
    nxt = re.search(r"^## ", rest, re.MULTILINE)
    return rest[: nxt.start()] if nxt else rest


def blocks(text: str, language: str) -> list[str]:
    return re.findall(r"```" + language + r"\n(.*?)```", text, re.DOTALL)


def test_the_required_sections_are_there_in_order():
    positions = [README.index(title) for title in SECTIONS]
    assert positions == sorted(positions)


def test_the_example_script_runs_and_prints_the_block_beside_it(monkeypatch):
    run = section("## Run it")
    scripts, outputs = blocks(run, "python"), blocks(run, "text")
    assert len(scripts) == 1 and len(outputs) == 1
    monkeypatch.chdir(PACKAGE_ROOT)
    captured = io.StringIO()
    with contextlib.redirect_stdout(captured):
        exec(compile(scripts[0], "README example", "exec"), {"__name__": "__readme__"})
    assert captured.getvalue() == outputs[0]


def test_the_shell_command_names_the_example_file_and_the_golden_file_exists():
    run = section("## Run it")
    assert "python -m genoarch_intake_ext assess examples/example_incomplete.synthetic.json" in run
    assert (PACKAGE_ROOT / "examples" / "example_incomplete.golden.json").is_file()
    assert "example_incomplete.golden.json" in run


def test_every_public_module_has_a_row_in_the_module_table():
    table = section("## What is in it")
    modules = sorted(p.stem for p in (PACKAGE_ROOT / "genoarch_intake_ext").glob("*.py") if not p.name.startswith("_"))
    assert modules
    for name in modules:
        assert re.search(r"^\| `" + name + r"` \|", table, re.MULTILINE), name


@pytest.mark.parametrize("name", [n for n in package.__all__ if not n.startswith("__")])
def test_every_exported_name_is_named_in_the_readme(name):
    assert name in README


def test_every_pool_task_has_a_row_in_the_status_table():
    table = section("## Status of the S19 pool tasks")
    for number in POOL_TASKS:
        assert re.search(r"^\| " + str(number) + r" ", table, re.MULTILINE), number


def test_the_default_assumed_table_matches_the_policy_object():
    table = section("## DEFAULT_ASSUMED choices")
    rows = [line.strip("|").split("|") for line in table.splitlines() if line.startswith("| `")]
    from_readme = {cells[0].strip().strip("`"): (cells[1].strip().strip("`"), cells[3].strip()) for cells in rows}
    from_code = {row.setting: (row.value, row.decision) for row in DEFAULT_POLICY.assumptions()}
    assert from_readme == from_code
    for cells in rows:  # the other value is a legal value of the same field
        other = cells[2].strip().strip("`")
        assert AdapterPolicy(**{cells[0].strip().strip("`"): other}) != DEFAULT_POLICY


def test_each_shim_in_the_table_exists_in_the_code():
    table = section("## Integration shims")
    names = re.findall(r"^\| `([a-z0-9_]+)\.([A-Za-z0-9_]+)` \|", table, re.MULTILINE)
    assert len(names) == 3
    for module, cls in names:
        imported = __import__("genoarch_intake_ext." + module, fromlist=[cls])
        assert hasattr(imported, cls)


def test_the_readme_lists_the_environment_switch_and_the_test_command():
    packages = section("## Packages")
    assert "GENOARCH_ALLOW_NETWORK=1" in packages
    assert "python -m pytest -q -p no:cacheprovider packages/genoarch_intake_ext" in packages


def test_the_readme_says_what_the_package_does_not_do_and_keeps_the_scope_line():
    assert "Research use only" in README
    assert "NOT_CALIBRATED_V0" in section("## What this does not do")
    assert len(re.findall(r"^- ", section("## What this does not do"), re.MULTILINE)) >= 5


def test_the_readme_has_no_emoji_and_no_non_ascii_character():
    assert README.isascii()
